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
    return {"id": pid, "role": role, "did_not_finalize": True,
            "counts_as_independent": role != "pilot"}
