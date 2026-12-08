"""Documented, controlled modifications for checking that verification detects change.

Each modification takes a snapshot (public_snapshot.py), returns a changed copy
and says what the verifier should conclude: a change to any committed field
must give a MISMATCH, and a change that is not part of the commitment (the
order records arrive in) must still MATCH. The original snapshot is never
altered, and nothing is written anywhere: these run only on the verifier's
local copy, never on TALA's records.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Modification:
    key: str
    description: str
    expect: str  # "MATCH" or "MISMATCH"
    apply: Callable[[dict], None]


def _first_doc(snapshot: dict) -> dict:
    """The package's first document in identifier order, as found in the project record."""
    wanted = sorted(snapshot["package"]["document_ids"])[0]
    return next(e for e in snapshot["project_record"]["evidence"] if e["id"] == wanted)


def _flip_hex(digest: str) -> str:
    last = digest[-1]
    return digest[:-1] + ("0" if last != "0" else "1")


def _rename(s):
    _first_doc(s)["name"] += " (revised)"


def _digest(s):
    doc = _first_doc(s)
    doc["sha256"] = _flip_hex(doc["sha256"])


def _status(s):
    doc = _first_doc(s)
    doc["status"] = "Rejected" if doc["status"] != "Rejected" else "Approved"


def _date(s):
    doc = _first_doc(s)
    doc["uploaded_date"] = "1999-01-01" if doc["uploaded_date"] != "1999-01-01" else "1999-01-02"


def _project_name(s):
    s["project_record"]["project"]["name"] += " "


def _drop(s):
    ids = s["package"]["document_ids"]
    if len(ids) < 2:
        raise ValueError("drop_document needs a package with at least two documents")
    gone = sorted(ids)[-1]
    ids.remove(gone)


def _reorder(s):
    s["package"]["document_ids"].reverse()
    s["project_record"]["evidence"].reverse()


MODIFICATIONS = {m.key: m for m in [
    Modification("document_digest", "Change one hex digit of the first document's SHA-256, "
                 "as if its file had been replaced.", "MISMATCH", _digest),
    Modification("document_name", "Append ' (revised)' to the first document's name.", "MISMATCH", _rename),
    Modification("document_status", "Change the first document's review status.", "MISMATCH", _status),
    Modification("document_date", "Change the first document's upload date.", "MISMATCH", _date),
    Modification("project_name", "Add a trailing space to the project name.", "MISMATCH", _project_name),
    Modification("drop_document", "Remove the last document from the package.", "MISMATCH", _drop),
    Modification("reorder_records", "Reverse the order of the package's document list and the "
                 "project's evidence list. Order is not committed, so this must still match.", "MATCH", _reorder),
]}


def apply(snapshot: dict, key: str) -> dict:
    """Return a modified deep copy of the snapshot. Raises KeyError for an unknown key."""
    modification = MODIFICATIONS[key]
    changed = copy.deepcopy(snapshot)
    modification.apply(changed)
    return changed
