import asyncio
import hashlib
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

from fastapi import (APIRouter, Body, Depends, FastAPI, File, Form,
                     HTTPException, Query, Response, UploadFile)
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel
from starlette.middleware.cors import CORSMiddleware

import bundle
import evidence as ev
import records as rc
import stellar_service as ss
import storage_service as storage
import two_party as tp
from auth import (create_access_token, get_current_user, hash_password,
                  require_roles, verify_password)

mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]

app = FastAPI(title="ISLA Proof API")
api = APIRouter(prefix="/api")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("isla")

ROLE_ADMIN = "LGU Administrator"
ROLE_REVIEWER = "LGU Reviewer"
ROLE_AUDITOR = "Auditor"

NO_ID = {"_id": 0}


def pilot_mode() -> bool:
    """TALA_PILOT_MODE=1 runs TALA for an LGU pilot (lgu-pilot/ACCESS_CONTROLS.md).

    Read on every call so a deployment's setting is the only switch.
    """
    return os.environ.get("TALA_PILOT_MODE", "").strip().lower() in {"1", "true", "yes", "on"}


def refuse_demo_in_pilot():
    if pilot_mode():
        raise HTTPException(404, "Demo controls are off in pilot mode")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def nid():
    return str(uuid.uuid4())


async def write_audit(action, user, project_id=None, milestone_id=None,
                      package_id=None, prev="-", result="-"):
    await db.audit_trail.insert_one({
        "id": nid(),
        "actor": user.get("email") if user else "public",
        "role": user.get("role") if user else "Public User",
        "action": action,
        "project_id": project_id,
        "milestone_id": milestone_id,
        "package_id": package_id,
        "previous_state": prev,
        "resulting_state": result,
        "timestamp": now_iso(),
    })


# ---------- Auth ----------
class LoginReq(BaseModel):
    email: str
    password: str


@api.post("/auth/login")
async def login(req: LoginReq):
    user = await db.users.find_one({"email": req.email.lower().strip()})
    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    safe = {"id": user["id"], "email": user["email"], "name": user["name"], "role": user["role"]}
    token = create_access_token(safe)
    return {"token": token, "user": safe}


@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return user


# ---------- LGUs ----------
@api.get("/lgus")
async def list_lgus():
    return await db.lgus.find({}, NO_ID).sort("name", 1).to_list(100)


# ---------- Dashboard ----------
@api.get("/dashboard/stats")
async def dashboard_stats():
    projects = await db.projects.find({}, NO_ID).to_list(1000)
    total_value = sum(p["value"] for p in projects)
    attested = await db.packages.count_documents({"status": "Attested"})
    recent = await db.audit_trail.find({}, NO_ID).sort("timestamp", -1).to_list(8)
    return {
        "total_projects": len(projects),
        "total_value": total_value,
        "in_progress": sum(1 for p in projects if p["status"] == "In Progress"),
        "completed": sum(1 for p in projects if p["status"] == "Completed"),
        "verified_proofs": attested,
        "requiring_review": sum(1 for p in projects if p["status"] == "Review Required"),
        "lgu_count": await db.lgus.count_documents({}),
        "recent_activity": recent,
    }


# ---------- Projects ----------
@api.get("/projects")
async def list_projects(lgu_id: str | None = None, status: str | None = None, q: str | None = None):
    query = {}
    if lgu_id:
        query["lgu_id"] = lgu_id
    if status:
        query["status"] = status
    if q:
        query["$or"] = [
            {"name": {"$regex": q, "$options": "i"}},
            {"project_code": {"$regex": q, "$options": "i"}},
            {"lgu_name": {"$regex": q, "$options": "i"}},
            {"contractor": {"$regex": q, "$options": "i"}},
        ]
    projects = await db.projects.find(query, NO_ID).sort("created_at", -1).to_list(200)
    # attach package counts
    for p in projects:
        p["package_count"] = await db.packages.count_documents({"project_id": p["id"]})
        p["attested_count"] = await db.packages.count_documents({"project_id": p["id"], "status": "Attested"})
    return projects


@api.get("/projects/{project_id}")
async def get_project(project_id: str):
    project = await db.projects.find_one({"id": project_id}, NO_ID)
    if not project:
        raise HTTPException(404, "Project not found")
    milestones = await db.milestones.find({"project_id": project_id}, NO_ID).sort("order", 1).to_list(50)
    evidence = await db.evidence.find({"project_id": project_id}, NO_ID).to_list(200)
    # strip private fields from public evidence view
    for e in evidence:
        e.pop("_original_name", None)
        has_file = bool(e.pop("storage_path", None))
        e["has_file"] = has_file
    packages = await db.packages.find({"project_id": project_id}, NO_ID).to_list(50)
    for pkg in packages:
        pkg.pop("canonical_json", None)
    return {"project": project, "milestones": milestones, "evidence": evidence, "packages": packages}


# ---------- Project and milestone editor (records.py) ----------
def _record_error(exc: rc.RecordError) -> HTTPException:
    return HTTPException(422, {"field": exc.field, "message": str(exc)})


async def _project_locks(project: dict) -> dict:
    packages = await db.packages.find({"project_id": project["id"]}, NO_ID).to_list(1000)
    return rc.project_locks(project, packages)


async def _milestone_locks(milestone: dict) -> dict:
    packages = await db.packages.find({"milestone_id": milestone["id"]}, NO_ID).to_list(1000)
    return rc.milestone_locks(milestone, packages)


def _changed_states(changed: dict) -> dict:
    """The audit trail's previous and resulting state for an edit, field by field."""
    keys = sorted(changed)
    return {"prev": "; ".join(f"{k}={changed[k][0]!r}" for k in keys)[:500],
            "result": "; ".join(f"{k}={changed[k][1]!r}" for k in keys)[:500]}


@api.get("/projects/{project_id}/locks")
async def project_record_locks(project_id: str, user: dict = Depends(require_roles(ROLE_ADMIN))):
    """Which project and milestone fields are locked by attested packages, and by which."""
    project = await db.projects.find_one({"id": project_id}, NO_ID)
    if not project:
        raise HTTPException(404, "Project not found")
    milestones = await db.milestones.find({"project_id": project_id}, NO_ID).to_list(200)
    return {
        "project": await _project_locks(project),
        "milestones": {m["id"]: await _milestone_locks(m) for m in milestones},
    }


@api.post("/projects")
async def create_project(payload: dict = Body(...), user: dict = Depends(require_roles(ROLE_ADMIN))):
    try:
        fields = rc.clean(payload, rc.PROJECT_VALIDATORS)
        for required in ("project_code", "name", "lgu_id", "value", "status", "progress"):
            if required not in fields:
                raise rc.RecordError(required, "is required")
        rc.check_dates(fields.get("start_date"), fields.get("target_completion"))
    except rc.RecordError as exc:
        raise _record_error(exc)
    lgu = await db.lgus.find_one({"id": fields["lgu_id"]}, NO_ID)
    if not lgu:
        raise _record_error(rc.RecordError("lgu_id", "is not a known LGU"))
    if await db.projects.find_one({"project_code": fields["project_code"]}, NO_ID):
        raise HTTPException(409, {"field": "project_code", "message": f"{fields['project_code']} is already in use"})
    project = {
        "funding_source": None, "contractor": None, "location": None, "start_date": None,
        "target_completion": None, "description": None,
        **fields, "id": nid(), "lgu_name": lgu["name"], "is_demo": not pilot_mode(), "created_at": now_iso(),
    }
    await db.projects.insert_one(project)
    project.pop("_id", None)
    await write_audit("PROJECT_CREATED", user, project_id=project["id"], result=f"{project['project_code']} {project['name']}")
    return project


@api.patch("/projects/{project_id}")
async def update_project(project_id: str, payload: dict = Body(...), user: dict = Depends(require_roles(ROLE_ADMIN))):
    project = await db.projects.find_one({"id": project_id}, NO_ID)
    if not project:
        raise HTTPException(404, "Project not found")
    try:
        fields = rc.clean(payload, rc.PROJECT_VALIDATORS)
        merged = {**project, **fields}
        rc.check_dates(merged.get("start_date"), merged.get("target_completion"))
        changed = rc.changes(project, fields)
        rc.refuse_locked(changed, await _project_locks(project))
    except rc.RecordError as exc:
        raise HTTPException(409 if "attested package" in str(exc) else 422, {"field": exc.field, "message": str(exc)})
    if not changed:
        return project
    update = {k: new for k, (_, new) in changed.items()}
    if "project_code" in update and await db.projects.find_one({"project_code": update["project_code"]}, NO_ID):
        raise HTTPException(409, {"field": "project_code", "message": f"{update['project_code']} is already in use"})
    if "lgu_id" in update:
        lgu = await db.lgus.find_one({"id": update["lgu_id"]}, NO_ID)
        if not lgu:
            raise _record_error(rc.RecordError("lgu_id", "is not a known LGU"))
        update["lgu_name"] = lgu["name"]
    update["updated_at"] = now_iso()
    await db.projects.update_one({"id": project_id}, {"$set": update})
    await write_audit("PROJECT_UPDATED", user, project_id=project_id, **_changed_states(changed))
    return {**project, **update}


@api.post("/projects/{project_id}/milestones")
async def create_milestone(project_id: str, payload: dict = Body(...), user: dict = Depends(require_roles(ROLE_ADMIN))):
    project = await db.projects.find_one({"id": project_id}, NO_ID)
    if not project:
        raise HTTPException(404, "Project not found")
    try:
        fields = rc.clean(payload, rc.MILESTONE_VALIDATORS)
        for required in ("event", "date", "responsible_office", "status", "verification_status"):
            if required not in fields:
                raise rc.RecordError(required, "is required")
    except rc.RecordError as exc:
        raise _record_error(exc)
    existing = await db.milestones.find({"project_id": project_id}, NO_ID).to_list(200)
    milestone = {
        "category": None, "amount": None, **fields,
        "title": fields.get("title") or fields["event"],
        "order": fields.get("order") or max((m.get("order", 0) for m in existing), default=0) + 1,
        "id": nid(), "project_id": project_id, "created_at": now_iso(),
    }
    await db.milestones.insert_one(milestone)
    milestone.pop("_id", None)
    await write_audit("MILESTONE_CREATED", user, project_id=project_id, milestone_id=milestone["id"],
                      result=f"{milestone['event']} ({milestone['date']})")
    return milestone


@api.patch("/milestones/{milestone_id}")
async def update_milestone(milestone_id: str, payload: dict = Body(...), user: dict = Depends(require_roles(ROLE_ADMIN))):
    milestone = await db.milestones.find_one({"id": milestone_id}, NO_ID)
    if not milestone:
        raise HTTPException(404, "Milestone not found")
    try:
        fields = rc.clean(payload, rc.MILESTONE_VALIDATORS)
        changed = rc.changes(milestone, fields)
        rc.refuse_locked(changed, await _milestone_locks(milestone))
    except rc.RecordError as exc:
        raise HTTPException(409 if "attested package" in str(exc) else 422, {"field": exc.field, "message": str(exc)})
    if not changed:
        return milestone
    update = {k: new for k, (_, new) in changed.items()}
    update["updated_at"] = now_iso()
    await db.milestones.update_one({"id": milestone_id}, {"$set": update})
    await write_audit("MILESTONE_UPDATED", user, project_id=milestone["project_id"], milestone_id=milestone_id,
                      **_changed_states(changed))
    return {**milestone, **update}


# ---------- Packages ----------
async def _gather_scope(package):
    project = await db.projects.find_one({"id": package["project_id"]}, NO_ID)
    milestone = None
    if package.get("milestone_id"):
        milestone = await db.milestones.find_one({"id": package["milestone_id"]}, NO_ID)
    docs = await db.evidence.find({"id": {"$in": package["document_ids"]}}, NO_ID).to_list(200)
    return project, milestone, docs


@api.get("/packages")
async def list_packages():
    packages = await db.packages.find({}, NO_ID).sort("created_at", -1).to_list(100)
    for pkg in packages:
        pkg.pop("canonical_json", None)
        proj = await db.projects.find_one({"id": pkg["project_id"]}, {"_id": 0, "name": 1, "lgu_name": 1})
        pkg["project_name"] = proj["name"] if proj else "Unknown"
        pkg["lgu_name"] = proj["lgu_name"] if proj else ""
    return packages


class CreatePackageReq(BaseModel):
    project_id: str
    milestone_id: str | None = None
    package_code: str | None = None
    document_ids: list[str] | None = None


def next_package_code(existing: list[str | None], year: int = 2026) -> str:
    """The next PKG-<year>-NNN code after the highest one in use.

    Codes used to be the package count plus one, so a deleted package let a
    later one reuse a code (PKG-2026-010 was issued twice). Verifiers name
    packages by code, so a code must identify exactly one package.
    """
    prefix = f"PKG-{year}-"
    numbers = [int(c[len(prefix):]) for c in existing
               if c and c.startswith(prefix) and c[len(prefix):].isdigit()]
    return f"{prefix}{max(numbers, default=0) + 1:03d}"


@api.post("/packages")
async def create_package(req: CreatePackageReq, user: dict = Depends(require_roles(ROLE_ADMIN))):
    project = await db.projects.find_one({"id": req.project_id}, NO_ID)
    if not project:
        raise HTTPException(404, "Project not found")
    milestone = None
    if req.milestone_id:
        milestone = await db.milestones.find_one({"id": req.milestone_id}, NO_ID)
    if req.document_ids:
        # Explicit multi-document selection (validated to belong to this project).
        docs = await db.evidence.find(
            {"id": {"$in": req.document_ids}, "project_id": req.project_id}, NO_ID
        ).to_list(200)
    else:
        q = {"project_id": req.project_id}
        if req.milestone_id:
            q["milestone_id"] = req.milestone_id
        docs = await db.evidence.find(q, NO_ID).to_list(200)
    if not docs:
        raise HTTPException(400, "No evidence available for this scope")
    canonical, pkg_hash = ev.compute_package_hash(project, milestone, docs)
    existing = [p.get("package_code") for p in await db.packages.find({}, {"_id": 0, "package_code": 1}).to_list(10000)]
    if req.package_code and req.package_code in existing:
        raise HTTPException(409, f"Package code {req.package_code} is already in use")
    code = req.package_code or next_package_code(existing)
    pkg = {
        "id": nid(), "package_code": code, "project_id": req.project_id,
        "milestone_id": req.milestone_id, "scope": "milestone" if milestone else "project",
        "document_ids": [d["id"] for d in docs], "canonical_json": canonical, "sha256": pkg_hash,
        "status": "Draft", "stellar_commitment": None, "stellar_tx": None, "stellar_ledger": None,
        "explorer_url": None, "horizon_url": None, "attested_at": None,
        # Pilot packages are real LGU records, not demonstration data.
        "is_demo": not pilot_mode(),
        "created_at": now_iso(),
    }
    await db.packages.insert_one(pkg)
    await write_audit("PACKAGE_CREATED", user, project_id=req.project_id, package_id=pkg["id"], result="Draft")
    await write_audit("HASH_GENERATED", user, project_id=req.project_id, package_id=pkg["id"], result=pkg_hash[:16] + "...")
    pkg.pop("_id", None)
    return pkg


@api.get("/packages/{package_id}")
async def get_package(package_id: str):
    pkg = await db.packages.find_one({"id": package_id}, NO_ID)
    if not pkg:
        raise HTTPException(404, "Package not found")
    project, milestone, docs = await _gather_scope(pkg)
    for d in docs:
        d.pop("_original_name", None)
    pkg["current_canonical"], pkg["current_sha256"] = ev.compute_package_hash(project, milestone, docs)
    pkg["documents"] = docs
    pkg["project_name"] = project["name"] if project else ""
    pkg["lgu_name"] = project["lgu_name"] if project else ""
    return pkg


def unapproved_documents(pkg: dict, docs: list[dict]) -> list[str]:
    """The package's document ids that are not Approved, missing records included."""
    approved = {d["id"] for d in docs if d.get("status") == "Approved"}
    return [doc_id for doc_id in pkg["document_ids"] if doc_id not in approved]


@api.post("/packages/{package_id}/attest")
async def attest_package(package_id: str, user: dict = Depends(require_roles(ROLE_ADMIN))):
    pkg = await db.packages.find_one({"id": package_id}, NO_ID)
    if not pkg:
        raise HTTPException(404, "Package not found")
    if pkg.get("stellar_tx"):
        raise HTTPException(400, "Package already attested")
    if two_party_config():
        # With two-party attestation on, TALA must not record a commitment on its own.
        raise HTTPException(409, "Two-party attestation is on: use Sign as TALA, then the reviewer co-signs")
    project, milestone, docs = await _gather_scope(pkg)
    if pilot_mode():
        unreviewed = unapproved_documents(pkg, docs)
        if unreviewed:
            raise HTTPException(409, "Every document must be approved by a reviewer before "
                                     f"attestation; not approved: {', '.join(unreviewed)}")
    _, pkg_hash = ev.compute_package_hash(project, milestone, docs)
    await write_audit("STELLAR_ATTESTATION_PREPARED", user, project_id=pkg["project_id"], package_id=package_id, result=pkg_hash)
    try:
        if ss.contract_enabled():
            res = await asyncio.to_thread(ss.attest_on_contract, package_id, pkg["project_id"], pkg_hash)
        else:
            res = await asyncio.to_thread(ss.anchor_commitment, pkg_hash)
    except Exception as exc:
        logger.exception("Stellar attestation failed")
        raise HTTPException(502, f"Stellar Testnet submission failed: {type(exc).__name__}")
    update = {
        "status": "Attested", "sha256": pkg_hash, "stellar_commitment": pkg_hash,
        "stellar_tx": res["tx_hash"], "stellar_ledger": res["ledger"],
        "explorer_url": res["explorer_url"], "horizon_url": res["horizon_url"],
        "stellar_method": res.get("method", "memo"),
        "contract_id": res.get("contract_id"), "contract_url": res.get("contract_url"),
        "attested_at": now_iso(),
    }
    await db.packages.update_one({"id": package_id}, {"$set": update})
    await db.evidence.update_many({"id": {"$in": pkg["document_ids"]}},
                                  {"$set": {"stellar_status": "Attested", "stellar_tx": res["tx_hash"]}})
    await write_audit("STELLAR_ATTESTATION_CONFIRMED", user, project_id=pkg["project_id"], package_id=package_id, result=res["tx_hash"])
    pkg.update(update)
    return pkg


# ---------- Two-party attestation (spec/attestation/two-party-v1.md) ----------
def two_party_config() -> dict | None:
    """The two-party account and the reviewer's key, or None when not configured."""
    account = os.environ.get("TALA_TWO_PARTY_ACCOUNT", "").strip()
    reviewer = os.environ.get("TALA_REVIEWER_PUBLIC_KEY", "").strip()
    if not account or not reviewer:
        return None
    return {"account": account, "tala": ss.PUBLIC_KEY, "reviewer": reviewer}


def _require_two_party() -> dict:
    config = two_party_config()
    if not config:
        raise HTTPException(503, "Two-party attestation is not configured "
                                 "(TALA_TWO_PARTY_ACCOUNT and TALA_REVIEWER_PUBLIC_KEY)")
    return config


class CosignReq(BaseModel):
    signed_xdr: str


@api.get("/two-party/config")
async def two_party_public_config():
    """Whether two-party attestation is on, and the account and keys a reviewer's wallet must match."""
    config = two_party_config()
    if not config:
        return {"enabled": False}
    return {"enabled": True, "network_passphrase": tp.NETWORK_PASSPHRASE, "account": config["account"],
            "signers": {"tala": config["tala"], "reviewer": config["reviewer"]}}


@api.get("/two-party/pending")
async def two_party_pending(user: dict = Depends(require_roles(ROLE_REVIEWER))):
    """Attestations TALA has signed that wait for the reviewer, with what the reviewer must check."""
    out = []
    for pkg in await db.packages.find({"pending_attestation": {"$ne": None}}, NO_ID).to_list(200):
        pending = pkg.get("pending_attestation")
        if not pending or pkg.get("stellar_tx"):
            continue
        project, milestone, docs = await _gather_scope(pkg)
        _, current = ev.compute_package_hash(project, milestone, docs)
        out.append({
            "package_id": pkg["id"], "package_code": pkg["package_code"], "project_id": pkg["project_id"],
            "project_name": project["name"] if project else "", "lgu_name": project["lgu_name"] if project else "",
            "milestone": {"title": milestone["title"], "date": milestone["date"], "amount": milestone.get("amount")} if milestone else None,
            "documents": [{"id": d["id"], "name": d["name"], "document_type": d["document_type"], "status": d["status"],
                           "sha256": d["sha256"], "has_file": bool(d.get("storage_path"))} for d in docs],
            "xdr": pending["xdr"], "tx_hash": pending["tx_hash"], "commitment": pending["commitment"],
            "current_commitment": current, "unchanged": current == pending["commitment"],
            "account": pending["account"], "signers": pending["signers"],
            "prepared_at": pending["prepared_at"], "prepared_by": pending.get("prepared_by"),
            "expires_at": pending.get("expires_at"),
        })
    return sorted(out, key=lambda p: p["prepared_at"])


@api.post("/packages/{package_id}/two-party/prepare")
async def prepare_two_party(package_id: str, user: dict = Depends(require_roles(ROLE_ADMIN))):
    """TALA builds the attestation transaction and signs it. The reviewer co-signs next."""
    config = _require_two_party()
    pkg = await db.packages.find_one({"id": package_id}, NO_ID)
    if not pkg:
        raise HTTPException(404, "Package not found")
    if pkg.get("stellar_tx"):
        raise HTTPException(400, "Package already attested")
    project, milestone, docs = await _gather_scope(pkg)
    if pilot_mode():
        unreviewed = unapproved_documents(pkg, docs)
        if unreviewed:
            raise HTTPException(409, "Every document must be approved by a reviewer before "
                                     f"attestation; not approved: {', '.join(unreviewed)}")
    _, pkg_hash = ev.compute_package_hash(project, milestone, docs)
    try:
        env = await asyncio.to_thread(tp.build_attestation, ss._server(), config["account"], pkg_hash)
    except Exception as exc:
        logger.exception("Could not build the two-party attestation")
        raise HTTPException(502, f"Stellar Testnet lookup failed: {type(exc).__name__}")
    xdr = tp.sign_xdr(env.to_xdr(), ss._keypair)
    pending = {
        "xdr": xdr, "tx_hash": env.hash_hex(), "commitment": pkg_hash,
        "account": config["account"], "signers": {"tala": config["tala"], "reviewer": config["reviewer"]},
        "prepared_at": now_iso(), "prepared_by": user.get("email"),
        "expires_at": datetime.fromtimestamp(env.transaction.preconditions.time_bounds.max_time, timezone.utc).isoformat(),
    }
    await db.packages.update_one({"id": package_id}, {"$set": {"pending_attestation": pending}})
    await write_audit("TWO_PARTY_ATTESTATION_PREPARED", user, project_id=pkg["project_id"],
                      package_id=package_id, result=pending["tx_hash"])
    return {"package_id": package_id, "network_passphrase": tp.NETWORK_PASSPHRASE, **pending}


@api.post("/packages/{package_id}/two-party/cosign")
async def cosign_two_party(package_id: str, req: CosignReq, user: dict = Depends(require_roles(ROLE_REVIEWER))):
    """Submit the transaction once the reviewer has signed it in their own wallet."""
    config = _require_two_party()
    pkg = await db.packages.find_one({"id": package_id}, NO_ID)
    if not pkg:
        raise HTTPException(404, "Package not found")
    if pkg.get("stellar_tx"):
        raise HTTPException(400, "Package already attested")
    pending = pkg.get("pending_attestation")
    if not pending:
        raise HTTPException(409, "No attestation is waiting for a reviewer signature")
    project, milestone, docs = await _gather_scope(pkg)
    _, pkg_hash = ev.compute_package_hash(project, milestone, docs)
    if pkg_hash != pending["commitment"]:
        raise HTTPException(409, "The package changed after TALA signed; prepare the attestation again")
    try:
        env = tp.check_cosigned(pending["xdr"], req.signed_xdr, config["tala"], config["reviewer"])
    except tp.CosignError as exc:
        raise HTTPException(400, str(exc))
    try:
        res = await asyncio.to_thread(tp.submit, ss._server(), env)
    except Exception as exc:
        codes = tp.rejection_codes(exc) if hasattr(exc, "extras") else {}
        logger.exception("Two-party attestation was rejected")
        raise HTTPException(502, f"Stellar Testnet rejected the attestation: {codes or type(exc).__name__}")
    tx_hash = res["hash"]
    # Keep what is needed to check the signatures after a Testnet reset (two-party-v1 §6).
    proof = {"envelope_xdr": env.to_xdr(), "captured_at": now_iso(), "horizon": ss.HORIZON_URL, "signer_history": None}
    try:
        proof["signer_history"] = await asyncio.to_thread(tp.signer_history, ss._server(), pending["account"], tx_hash)
    except Exception as exc:
        logger.warning("Could not record the signer history for %s: %s", tx_hash, type(exc).__name__)
    update = {
        "status": "Attested", "sha256": pkg_hash, "stellar_commitment": pkg_hash,
        "stellar_tx": tx_hash, "stellar_ledger": res.get("ledger"),
        "explorer_url": f"{ss.EXPLORER_BASE}/{tx_hash}",
        "horizon_url": f"{ss.HORIZON_URL}/transactions/{tx_hash}",
        "stellar_method": tp.METHOD, "two_party_account": pending["account"],
        "two_party_signers": pending["signers"], "two_party_proof": proof, "attested_at": now_iso(),
        "pending_attestation": None,
    }
    await db.packages.update_one({"id": package_id}, {"$set": update})
    await db.evidence.update_many({"id": {"$in": pkg["document_ids"]}},
                                  {"$set": {"stellar_status": "Attested", "stellar_tx": tx_hash}})
    await write_audit("TWO_PARTY_ATTESTATION_CONFIRMED", user, project_id=pkg["project_id"],
                      package_id=package_id, result=tx_hash)
    pkg.update(update)
    return pkg


async def _read_evidence_file(doc: dict) -> bytes | None:
    """A document's stored file, or None if it can't be read (the bundle says so)."""
    try:
        data, _ = await asyncio.to_thread(storage.get_object, doc["storage_path"])
        return data
    except Exception as exc:
        logger.warning("Could not read evidence %s for a bundle: %s", doc["id"], type(exc).__name__)
        return None


@api.get("/packages/{package_id}/bundle")
async def export_bundle(package_id: str,
                        user: dict = Depends(require_roles(ROLE_ADMIN, ROLE_REVIEWER, ROLE_AUDITOR))):
    """Download a portable evidence bundle (spec/bundle/v1.md) for staff with access to the evidence."""
    pkg = await db.packages.find_one({"id": package_id}, NO_ID)
    if not pkg:
        raise HTTPException(404, "Package not found")
    project, milestone, docs = await _gather_scope(pkg)
    if not project:
        raise HTTPException(404, "Project not found")
    files = {d["id"]: await _read_evidence_file(d) for d in docs if d.get("storage_path")}
    data, index = await asyncio.to_thread(
        bundle.build_bundle, pkg, project, milestone, docs, files, user, now_iso())
    included = sum(1 for d in index["documents"] if d["file"])
    await write_audit("EVIDENCE_BUNDLE_EXPORTED", user, project_id=pkg["project_id"], package_id=package_id,
                      result=f"{included}/{len(index['documents'])} files, {index['manifest']['sha256'][:16]}...")
    filename = f"{bundle.bundle_root(pkg)}.zip"
    return Response(content=data, media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
    })


# ---------- Verification (public) ----------
def missing_records(pkg: dict, docs: list[dict]) -> list[str]:
    """The package's committed document ids that no longer have a record."""
    found = {d["id"] for d in docs}
    return [doc_id for doc_id in pkg["document_ids"] if doc_id not in found]


@api.get("/verify/{project_id}/{package_id}")
async def verify(project_id: str, package_id: str):
    pkg = await db.packages.find_one({"id": package_id, "project_id": project_id}, NO_ID)
    if not pkg:
        raise HTTPException(404, "Package not found for this project")
    project, milestone, docs = await _gather_scope(pkg)
    _, current_hash = ev.compute_package_hash(project, milestone, docs)

    onchain_hash = pkg.get("stellar_commitment")
    onchain = None
    if pkg.get("stellar_tx"):
        try:
            if pkg.get("stellar_method") == "soroban":
                onchain = await asyncio.to_thread(ss.read_contract_attestation, package_id)
            else:
                onchain = await asyncio.to_thread(ss.fetch_onchain_commitment, pkg["stellar_tx"])
            if onchain and onchain.get("onchain_sha256"):
                onchain_hash = onchain["onchain_sha256"]
        except Exception:
            logger.warning("Could not read on-chain record; using stored commitment")

    if not pkg.get("stellar_tx"):
        result = "NOT_ATTESTED"
    elif current_hash == onchain_hash:
        result = "VERIFIED"
    else:
        result = "TAMPERED"

    await write_audit("VERIFICATION_PERFORMED", None, project_id=project_id, package_id=package_id, result=result)
    return {
        "result": result,
        "project_id": project_id,
        "project_name": project["name"] if project else "",
        "lgu_name": project["lgu_name"] if project else "",
        "package_code": pkg["package_code"],
        "current_sha256": current_hash,
        "stellar_commitment": onchain_hash,
        "stellar_tx": pkg.get("stellar_tx"),
        "stellar_ledger": pkg.get("stellar_ledger"),
        "explorer_url": pkg.get("explorer_url"),
        "horizon_url": pkg.get("horizon_url"),
        "stellar_method": pkg.get("stellar_method", "memo"),
        "contract_id": pkg.get("contract_id"),
        "contract_url": pkg.get("contract_url"),
        "attested_at": pkg.get("attested_at"),
        "onchain": onchain,
        # Count what was committed, not what was found: a package whose document
        # records were deleted would otherwise show fewer documents than it attested.
        "document_count": len(pkg["document_ids"]),
        "missing_document_ids": missing_records(pkg, docs),
    }


# ---------- Evidence review (reviewer) ----------
class ReviewReq(BaseModel):
    # Anything else used to be stored as the document's status as given.
    decision: Literal["Approved", "Rejected"]


@api.post("/evidence/{evidence_id}/review")
async def review_evidence(evidence_id: str, req: ReviewReq, user: dict = Depends(require_roles(ROLE_REVIEWER))):
    e = await db.evidence.find_one({"id": evidence_id}, NO_ID)
    if not e:
        raise HTTPException(404, "Evidence not found")
    prev = e["status"]
    await db.evidence.update_one({"id": evidence_id}, {"$set": {"status": req.decision}})
    await write_audit("EVIDENCE_REVIEWED", user, project_id=e["project_id"],
                      milestone_id=e["milestone_id"], prev=prev, result=req.decision)
    return {"ok": True, "evidence_id": evidence_id, "status": req.decision}


# ---------- Audit trail ----------
@api.get("/audit")
async def audit_trail(project_id: str | None = None,
                      user: dict = Depends(require_roles(ROLE_ADMIN, ROLE_REVIEWER, ROLE_AUDITOR))):
    query = {"project_id": project_id} if project_id else {}
    return await db.audit_trail.find(query, NO_ID).sort("timestamp", -1).to_list(500)


# ---------- Demo: tamper / restore ----------
@api.post("/demo/tamper/{package_id}")
async def demo_tamper(package_id: str, user: dict = Depends(require_roles(ROLE_ADMIN))):
    refuse_demo_in_pilot()
    pkg = await db.packages.find_one({"id": package_id}, NO_ID)
    if not pkg or not pkg["document_ids"]:
        raise HTTPException(404, "Package or evidence not found")
    doc_id = pkg["document_ids"][0]
    e = await db.evidence.find_one({"id": doc_id})
    if "_original_name" not in e:
        await db.evidence.update_one({"id": doc_id}, {"$set": {"_original_name": e["name"]}})
    await db.evidence.update_one({"id": doc_id},
                                 {"$set": {"name": "[TAMPERED] " + e["name"]}})
    await write_audit("DEMO_TAMPER_APPLIED", user, project_id=pkg["project_id"], package_id=package_id,
                      prev="original metadata", result="mutated metadata (tamper demo)")
    return {"ok": True, "message": "Evidence metadata modified for demo."}


@api.post("/demo/restore/{package_id}")
async def demo_restore(package_id: str, user: dict = Depends(require_roles(ROLE_ADMIN))):
    refuse_demo_in_pilot()
    pkg = await db.packages.find_one({"id": package_id}, NO_ID)
    if not pkg or not pkg["document_ids"]:
        raise HTTPException(404, "Package or evidence not found")
    doc_id = pkg["document_ids"][0]
    e = await db.evidence.find_one({"id": doc_id})
    if e.get("_original_name"):
        await db.evidence.update_one({"id": doc_id},
                                     {"$set": {"name": e["_original_name"]}, "$unset": {"_original_name": ""}})
    await write_audit("DEMO_TAMPER_RESTORED", user, project_id=pkg["project_id"], package_id=package_id,
                      prev="mutated metadata", result="restored original (demo)")
    return {"ok": True, "message": "Evidence metadata restored."}


# ---------- Evidence upload (admin, off-chain storage) ----------
@api.post("/milestones/{milestone_id}/evidence")
async def upload_evidence(
    milestone_id: str,
    name: str = Form(...),
    document_type: str = Form(...),
    file: UploadFile = File(...),
    user: dict = Depends(require_roles(ROLE_ADMIN)),
):
    milestone = await db.milestones.find_one({"id": milestone_id}, NO_ID)
    if not milestone:
        raise HTTPException(404, "Milestone not found")
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file")
    sha = hashlib.sha256(data).hexdigest()
    ext = file.filename.rsplit(".", 1)[-1].lower() if file.filename and "." in file.filename else "bin"
    path = f"{storage.APP_NAME}/evidence/{milestone['project_id']}/{uuid.uuid4()}.{ext}"
    content_type = file.content_type or storage.mime_for(file.filename or "file")
    try:
        result = await asyncio.to_thread(storage.put_object, path, data, content_type)
    except Exception as exc:
        logger.exception("Storage upload failed")
        raise HTTPException(502, f"Storage upload failed: {type(exc).__name__}")
    doc = {
        "id": nid(), "project_id": milestone["project_id"], "milestone_id": milestone_id,
        "name": name, "document_type": document_type,
        "uploaded_date": datetime.now(timezone.utc).date().isoformat(),
        "sha256": sha, "status": "Submitted", "stellar_status": "Not Attested", "stellar_tx": None,
        "content_note": "Sensitive contents stored off-chain.",
        "storage_path": result["path"], "original_filename": file.filename,
        "content_type": content_type, "size": result.get("size", len(data)),
        "is_demo": False, "created_at": now_iso(),
    }
    await db.evidence.insert_one(doc)
    await write_audit("EVIDENCE_UPLOADED", user, project_id=milestone["project_id"],
                      milestone_id=milestone_id, result=f"{name} ({sha[:12]}…)")
    doc.pop("_id", None)
    doc.pop("storage_path", None)
    return doc


@api.get("/evidence/{evidence_id}/download")
async def download_evidence(evidence_id: str, user: dict = Depends(get_current_user)):
    # Any signed-in staff role may download; the dependency makes that visible
    # to access_matrix.py instead of hiding the check in the body.
    e = await db.evidence.find_one({"id": evidence_id}, NO_ID)
    if not e or not e.get("storage_path"):
        raise HTTPException(404, "File not available")
    data, content_type = await asyncio.to_thread(storage.get_object, e["storage_path"])
    return Response(content=data, media_type=e.get("content_type", content_type))


# ---------- LGU pilot requests ----------
class PilotReq(BaseModel):
    full_name: str
    position: str | None = None
    organization: str
    email: str
    location: str | None = None
    interest: str | None = None
    message: str | None = None


@api.post("/pilot")
async def pilot_request(req: PilotReq):
    doc = {"id": nid(), **req.model_dump(), "created_at": now_iso(), "status": "new"}
    await db.pilot_requests.insert_one(doc)
    doc.pop("_id", None)
    return {"ok": True, "message": "Pilot access request received.", "id": doc["id"]}


@api.get("/pilot")
async def list_pilot_requests(user: dict = Depends(require_roles(ROLE_ADMIN))):
    return await db.pilot_requests.find({}, NO_ID).sort("created_at", -1).to_list(500)


@api.get("/")
async def root():
    return {"service": "TALA", "org": "ISLA Camp Center, Inc.", "network": "stellar-testnet", "status": "ok",
            "pilot_mode": pilot_mode()}


app.include_router(api)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
    # Lets the browser read the bundle's file name on a cross-origin download.
    expose_headers=["Content-Disposition"],
)


async def seed_users():
    await db.users.create_index("email", unique=True)
    accounts = [
        (os.environ["ADMIN_EMAIL"], os.environ["ADMIN_PASSWORD"], "Maria Santos", ROLE_ADMIN),
        (os.environ["REVIEWER_EMAIL"], os.environ["REVIEWER_PASSWORD"], "Jose Dela Cruz", ROLE_REVIEWER),
        (os.environ["AUDITOR_EMAIL"], os.environ["AUDITOR_PASSWORD"], "Ana Reyes", ROLE_AUDITOR),
    ]
    for email, pw, name, role in accounts:
        email = email.lower().strip()
        existing = await db.users.find_one({"email": email})
        if existing is None:
            await db.users.insert_one({
                "id": nid(), "email": email, "password_hash": hash_password(pw),
                "name": name, "role": role, "created_at": now_iso(),
            })
        elif not verify_password(pw, existing["password_hash"]):
            await db.users.update_one({"email": email}, {"$set": {"password_hash": hash_password(pw)}})


@app.on_event("startup")
async def on_startup():
    await seed_users()
    try:
        await asyncio.to_thread(storage.init_storage)
        logger.info("Object storage initialized")
    except Exception as exc:
        logger.warning("Storage init failed (uploads may be unavailable): %s", exc)


@app.on_event("shutdown")
async def on_shutdown():
    client.close()
