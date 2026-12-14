"""Internal validation: the bounded pilot workflow, run as each representative role.

This walks lgu-pilot/WORKFLOW.md end to end through the real FastAPI app in
pilot mode: an evidence submitter uploads, a reviewer approves, the system
administrator packages and attests, the public verifies, a staff verifier
exports a bundle, and a later change is caught. At every step the roles that
must be refused are tried as well. Stellar and object storage are replaced by
fakes; MongoDB by an in-memory store. lgu-pilot/INTERNAL_VALIDATION.md reports
what this shows and what it does not.
"""
import io
import zipfile

import pytest

from test_bundle_endpoint import _Collection, _matches, client  # noqa: F401  (fixture)
import auth
import bundle_fixtures as fx
import bundle_verify as bv
import server

ADMIN, REVIEWER, AUDITOR = server.ROLE_ADMIN, server.ROLE_REVIEWER, server.ROLE_AUDITOR
TX = "e1" * 32


class _Store(_Collection):
    async def update_one(self, query, update):
        for doc in self.docs:
            if _matches(doc, query):
                doc.update(update.get("$set", {}))
                return

    async def update_many(self, query, update):
        for doc in self.docs:
            if _matches(doc, query):
                doc.update(update.get("$set", {}))

    async def count_documents(self, query):
        return sum(1 for d in self.docs if _matches(d, query))


class _DB:
    def __init__(self):
        self.projects = _Store([fx.PROJECT])
        self.milestones = _Store([dict(fx.MILESTONE, project_id="p1")])
        self.evidence = _Store()
        self.packages = _Store()
        self.audit_trail = _Store()


def _as(role, who):
    """Headers for a named pilot account; ``who`` shows up in the audit trail."""
    user = {"id": who, "email": f"{who}@pilot.example.gov.ph", "name": who, "role": role}
    return {"Authorization": f"Bearer {auth.create_access_token(user)}"}


SUBMITTER = _as(ADMIN, "submitter")
SYSADMIN = _as(ADMIN, "sysadmin")
REVIEW = _as(REVIEWER, "reviewer")
VERIFY = _as(AUDITOR, "verifier")
PUBLIC = {}


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setenv("TALA_PILOT_MODE", "1")
    db = _DB()
    monkeypatch.setattr(server, "db", db)
    files = {}

    def put_object(path, data, _content_type):
        files[path] = data
        return {"path": path, "size": len(data)}

    monkeypatch.setattr(server.storage, "put_object", put_object)
    monkeypatch.setattr(server.storage, "get_object", lambda p: (files[p], "application/octet-stream"))
    chain = {}

    def anchor(commitment):
        chain[TX] = commitment
        return {"tx_hash": TX, "ledger": 4242, "explorer_url": "https://stellar.expert/explorer/testnet/tx/" + TX,
                "horizon_url": "https://horizon-testnet.stellar.org/transactions/" + TX}

    monkeypatch.setattr(server.ss, "contract_enabled", lambda: False)
    monkeypatch.setattr(server.ss, "anchor_commitment", anchor)
    monkeypatch.setattr(server.ss, "fetch_onchain_commitment", lambda tx: {"onchain_sha256": chain[tx]})
    return db


def _upload(client, headers, name, data):
    return client.post("/api/milestones/m1/evidence", headers=headers,
                       data={"name": name, "document_type": "Inspection Report"},
                       files={"file": (f"{name}.pdf", data, "application/pdf")})


def test_pilot_workflow_end_to_end(world, client):
    db = world

    # 3. Evidence submission: only the submitter's account can upload.
    for headers, code in ((REVIEW, 403), (VERIFY, 403), (PUBLIC, 401)):
        assert _upload(client, headers, "x", b"x").status_code == code
    docs = [_upload(client, SUBMITTER, name, data).json()
            for name, data in (("Inspection report", fx.FILE_A), ("Site photo", fx.FILE_B))]
    assert [d["status"] for d in docs] == ["Submitted", "Submitted"]
    assert all("storage_path" not in d for d in docs)

    # 5. Package and 6. SHA-256: made by the system administrator only.
    for headers, code in ((REVIEW, 403), (VERIFY, 403), (PUBLIC, 401)):
        assert client.post("/api/packages", json={"project_id": "p1", "milestone_id": "m1"},
                           headers=headers).status_code == code
    pkg = client.post("/api/packages", json={"project_id": "p1", "milestone_id": "m1"}, headers=SYSADMIN).json()
    assert pkg["status"] == "Draft" and pkg["is_demo"] is False and len(pkg["sha256"]) == 64

    # 7 before 4: attestation waits for review.
    res = client.post(f"/api/packages/{pkg['id']}/attest", headers=SYSADMIN)
    assert res.status_code == 409

    # 4. Review: only the reviewer decides.
    for headers, code in ((SUBMITTER, 403), (VERIFY, 403), (PUBLIC, 401)):
        assert client.post(f"/api/evidence/{docs[0]['id']}/review", json={"decision": "Approved"},
                           headers=headers).status_code == code
    for d in docs:
        assert client.post(f"/api/evidence/{d['id']}/review", json={"decision": "Approved"},
                           headers=REVIEW).status_code == 200

    # 7. Attestation: the reviewer and verifier cannot attest; the administrator can.
    for headers, code in ((REVIEW, 403), (VERIFY, 403), (PUBLIC, 401)):
        assert client.post(f"/api/packages/{pkg['id']}/attest", headers=headers).status_code == code
    attested = client.post(f"/api/packages/{pkg['id']}/attest", headers=SYSADMIN).json()
    assert attested["status"] == "Attested" and attested["stellar_tx"] == TX

    # 8. Public verification, no account.
    body = client.get(f"/api/verify/p1/{pkg['id']}").json()
    assert body["result"] == "VERIFIED"
    assert body["stellar_commitment"] == attested["sha256"]

    # Staff verifier exports a bundle that verifies offline; the public cannot.
    assert client.get(f"/api/packages/{pkg['id']}/bundle").status_code == 401
    res = client.get(f"/api/packages/{pkg['id']}/bundle", headers=VERIFY)
    assert res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
        files = {i.filename.split("/", 1)[1]: zf.read(i) for i in zf.infolist()}
    report = bv.Report()
    assert bv.result_of(report, bv.verify_files(files, report)) == "VERIFIED"

    # Evidence files stay private; the audit trail is staff-only.
    assert client.get(f"/api/evidence/{docs[0]['id']}/download").status_code == 401
    assert client.get("/api/audit").status_code == 401
    assert client.post("/api/demo/tamper/" + pkg["id"], headers=SYSADMIN).status_code == 404

    # A later change to an attested record is caught.
    db.evidence.docs[0]["name"] = "Inspection report (edited)"
    assert client.get(f"/api/verify/p1/{pkg['id']}").json()["result"] == "TAMPERED"

    # Every step is in the audit trail, attributed to the account that took it.
    trail = [(e["action"], e["actor"].split("@")[0]) for e in db.audit_trail.docs]
    assert trail == [
        ("EVIDENCE_UPLOADED", "submitter"), ("EVIDENCE_UPLOADED", "submitter"),
        ("PACKAGE_CREATED", "sysadmin"), ("HASH_GENERATED", "sysadmin"),
        ("EVIDENCE_REVIEWED", "reviewer"), ("EVIDENCE_REVIEWED", "reviewer"),
        ("STELLAR_ATTESTATION_PREPARED", "sysadmin"), ("STELLAR_ATTESTATION_CONFIRMED", "sysadmin"),
        ("VERIFICATION_PERFORMED", "public"),
        ("EVIDENCE_BUNDLE_EXPORTED", "verifier"),
        ("VERIFICATION_PERFORMED", "public"),
    ]


def test_submitter_account_can_still_package_and_attest(world, client):
    """The known gap: TALA cannot tell the submitter from the administrator.

    Both sign in as LGU Administrator, so separation of duties rests on the
    weekly audit-trail check in lgu-pilot/ROLES.md. If a submitter role is
    added, this test should change to expect 403.
    """
    doc = _upload(client, SUBMITTER, "Report", fx.FILE_A).json()
    client.post(f"/api/evidence/{doc['id']}/review", json={"decision": "Approved"}, headers=REVIEW)
    pkg = client.post("/api/packages", json={"project_id": "p1", "milestone_id": "m1"}, headers=SUBMITTER)
    assert pkg.status_code == 200
    assert client.post(f"/api/packages/{pkg.json()['id']}/attest", headers=SUBMITTER).status_code == 200
