"""Run and record independent verification attempts of attested evidence packages.

One attempt is: reconstruct a package from a saved snapshot of its records
(reconstruct.py), optionally after a documented controlled modification
(controlled_changes.py), look up the attestation transaction on Stellar
Testnet with the Stellar SDK (attestation_lookup.py), compare the two hashes,
and record the outcome with everything needed to repeat it.

The protocol for participants is verification/README.md.
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
import time
import uuid
from datetime import datetime, timezone

import attestation_lookup as al
import controlled_changes as cc
import reconstruct as rc

RECORD_FORMAT = "tala.verification-attempt.v1"

# Outcomes, from best to worst.
MATCH = "MATCH"                          # reconstructed hash equals the on-chain commitment
MISMATCH = "MISMATCH"                    # both hashes known, and they differ
NOT_RECONSTRUCTABLE = "NOT_RECONSTRUCTABLE"  # the records needed to rebuild the package are missing
NOT_ATTESTED = "NOT_ATTESTED"            # the package has no attestation transaction
LOOKUP_FAILED = "LOOKUP_FAILED"          # the transaction could not be fetched or decoded
ERROR = "ERROR"                          # anything else: see exceptions
OUTCOMES = (MATCH, MISMATCH, NOT_RECONSTRUCTABLE, NOT_ATTESTED, LOOKUP_FAILED, ERROR)


def compare(reconstruction: rc.Reconstruction, onchain: al.OnChainAttestation | None) -> tuple[str, list[str]]:
    """Decide the outcome of one attempt and list anything unexpected on the way."""
    exceptions = []
    if reconstruction.commitment and not reconstruction.implementations_agree:
        exceptions.append("evidence.py and the reference implementation disagree: "
                          f"{reconstruction.commitment} vs {reconstruction.reference_commitment}")
    if onchain is not None:
        exceptions.extend(onchain.notes)
        if not onchain.successful:
            exceptions.append(f"transaction {onchain.tx_hash} did not succeed")
    if reconstruction.error:
        exceptions.append(reconstruction.error)
        return NOT_RECONSTRUCTABLE, exceptions
    if onchain is None or onchain.commitment is None:
        return LOOKUP_FAILED, exceptions
    if not onchain.successful:
        return MISMATCH, exceptions
    if reconstruction.commitment == onchain.commitment:
        return MATCH, exceptions
    return MISMATCH, exceptions


def environment() -> dict:
    """Where the attempt ran, for reproducibility comparisons."""
    try:
        from importlib.metadata import version
        sdk = version("stellar-sdk")
    except Exception:  # pragma: no cover - not installed as a distribution
        sdk = None
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "os": platform.system(),
        "os_release": platform.release(),
        "machine": platform.machine(),
        "stellar_sdk": sdk,
        "byteorder": sys.byteorder,
    }


def snapshot_digest(snapshot: dict) -> str:
    """SHA-256 of the snapshot's records in canonical JSON, independent of file formatting."""
    body = {"package": snapshot["package"], "project_record": snapshot["project_record"]}
    data = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- Participants and independence ----------

ROLES = ("reviewer", "auditor", "validation_participant", "pilot")


class IndependenceError(ValueError):
    """The participant finalized the package, so their attempt would not be independent."""


def check_participant(participant: dict, finalized_by: list[str]) -> dict:
    """Validate who is making the attempt, and that they did not finalize the package.

    `participant` is {"id", "role", "did_not_finalize"}. The id is a pseudonym
    (P01, P02, ...) from the study's roster, never a name or e-mail.
    `finalized_by` lists the pseudonyms of whoever created or attested the
    package. Pilot runs (role "pilot") check the tooling and never count
    towards the study's independent attempts.
    """
    pid = (participant.get("id") or "").strip()
    role = participant.get("role")
    if not pid:
        raise ValueError("participant id is required")
    if "@" in pid or " " in pid:
        raise ValueError("participant id must be a pseudonym such as P01, not a name or e-mail")
    if role not in ROLES:
        raise ValueError(f"participant role must be one of {', '.join(ROLES)}")
    if pid in finalized_by:
        raise IndependenceError(f"{pid} finalized this package and cannot verify it")
    if role != "pilot" and participant.get("did_not_finalize") is not True:
        raise IndependenceError(f"{pid} has not confirmed they did not finalize this package")
    return {"id": pid, "role": role, "did_not_finalize": participant.get("did_not_finalize") is True,
            "counts_as_independent": role != "pilot"}


# ---------- Attempts ----------

def run_attempt(snapshot: dict, participant: dict, *, finalized_by: list[str],
                modification: str | None = None, lookup=None, horizon: str = al.DEFAULT_HORIZON,
                notes: str = "", now=_utcnow, clock=time.monotonic) -> dict:
    """Run one verification attempt and return its record.

    The participant is checked first, so an attempt that would not be
    independent is never run. `modification` names a controlled change from
    controlled_changes.py, applied to a copy of the snapshot before
    reconstruction; the record then states the expected outcome too.
    """
    who = check_participant(participant, finalized_by)
    started_at, t0 = now(), clock()
    package = snapshot["package"]
    record = {
        "format": RECORD_FORMAT,
        "attempt_id": str(uuid.uuid4()),
        "started_at": started_at,
        "participant": who,
        "package": {"package_id": package.get("id"), "package_code": package.get("package_code"),
                    "project_id": package.get("project_id"),
                    "document_count": len(package.get("document_ids", []))},
        "snapshot": {"sha256": snapshot_digest(snapshot), "sources": snapshot.get("sources", [])},
        "modification": None,
        "expected": MATCH,
        "transaction": {"tx_hash": package.get("stellar_tx"), "ledger": package.get("stellar_ledger"),
                        "horizon": horizon},
        "environment": environment(),
        "notes": notes,
    }

    exceptions = []
    working = snapshot
    if modification:
        change = cc.MODIFICATIONS[modification]
        record["modification"] = {"key": change.key, "description": change.description}
        record["expected"] = change.expect
        try:
            working = cc.apply(snapshot, modification)
        except ValueError as exc:
            exceptions.append(f"modification not applicable: {exc}")

    reconstruction = rc.reconstruct(rc.scope_from_snapshot(working["package"], working["project_record"]))
    record["reconstruction"] = {
        "commitment": reconstruction.commitment,
        "reference_commitment": reconstruction.reference_commitment,
        "implementations_agree": reconstruction.implementations_agree,
        "canonical_bytes": len(reconstruction.canonical) if reconstruction.canonical else None,
        "missing_document_ids": reconstruction.scope.missing_document_ids,
    }

    onchain = None
    if not package.get("stellar_tx"):
        outcome = NOT_ATTESTED
    else:
        try:
            onchain = (lookup or al.lookup)(package["stellar_tx"], horizon=horizon)
        except al.AttestationLookupError as exc:
            exceptions.append(str(exc))
        outcome, found = compare(reconstruction, onchain)
        exceptions.extend(found)
    if onchain is not None:
        record["transaction"].update({
            "successful": onchain.successful, "ledger": onchain.ledger, "created_at": onchain.created_at,
            "source_account": onchain.source_account, "method": onchain.method,
            "onchain_commitment": onchain.commitment, "contract_id": onchain.contract_id,
            "horizon_url": onchain.horizon_url, "explorer_url": onchain.explorer_url,
        })
        if package.get("stellar_ledger") is not None and onchain.ledger != package["stellar_ledger"]:
            exceptions.append(f"TALA records ledger {package['stellar_ledger']}, Horizon says {onchain.ledger}")
        recorded = package.get("stellar_commitment")
        if recorded and onchain.commitment and recorded != onchain.commitment:
            exceptions.append("the commitment TALA stored differs from the one on Stellar")

    record["outcome"] = outcome
    record["as_expected"] = outcome == record["expected"]
    record["exceptions"] = exceptions
    record["duration_ms"] = round((clock() - t0) * 1000)
    return record


# ---------- Storing attempts ----------

REQUIRED_KEYS = ("format", "attempt_id", "started_at", "participant", "package", "snapshot",
                 "expected", "outcome", "as_expected", "transaction", "reconstruction",
                 "environment", "exceptions")


def attempt_filename(record: dict) -> str:
    """<date>-<participant>-<package code>-<short id>.json, sortable by time."""
    day = record["started_at"][:10]
    code = (record["package"].get("package_code") or "package").replace("/", "-")
    suffix = "-" + record["modification"]["key"] if record.get("modification") else ""
    return f"{day}-{record['participant']['id']}-{code}{suffix}-{record['attempt_id'][:8]}.json"


def save_attempt(record: dict, directory) -> str:
    from pathlib import Path
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / attempt_filename(record)
    path.write_bytes((json.dumps(record, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return str(path)


def validate_attempt(record: dict) -> list[str]:
    """Problems that make a record unusable in the study report (empty if none)."""
    problems = [f"missing {k}" for k in REQUIRED_KEYS if k not in record]
    if problems:
        return problems
    if record["format"] != RECORD_FORMAT:
        problems.append(f"format is {record['format']!r}")
    if record["outcome"] not in OUTCOMES:
        problems.append(f"unknown outcome {record['outcome']!r}")
    if record["as_expected"] != (record["outcome"] == record["expected"]):
        problems.append("as_expected does not follow from outcome and expected")
    if record["participant"].get("counts_as_independent") and not record["participant"].get("did_not_finalize"):
        problems.append("counted as independent without confirming the participant did not finalize")
    return problems


def load_attempts(directory) -> tuple[list[dict], dict[str, list[str]]]:
    """Read every attempt record in a folder. Returns (valid records, {file: problems})."""
    from pathlib import Path
    records, rejected = [], {}
    for path in sorted(Path(directory).glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            rejected[path.name] = [f"not JSON: {exc}"]
            continue
        problems = validate_attempt(record)
        if problems:
            rejected[path.name] = problems
        else:
            records.append(record)
    records.sort(key=lambda r: (r["started_at"], r["attempt_id"]))
    return records, rejected
