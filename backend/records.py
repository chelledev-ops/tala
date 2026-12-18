"""Project and milestone records: validation, and which fields an attestation locks.

Some project and milestone fields are part of every evidence package's
commitment (spec/canonicalization/v1.md §3.2 and §3.3). Changing one of them
after a package that covers the record has been attested would make that
package fail verification, as if it had been tampered with. So once a record
is covered by an attested package, those fields are locked: the editor refuses
the change and says why. A correction is made openly, as a new package, not by
rewriting what was attested. Fields outside the commitment stay editable.

This module has no database access; the server passes the records in.
"""
from __future__ import annotations

import re
from datetime import date

# Fields that are copied into the package payload (and so into the commitment).
PROJECT_COMMITTED = ("project_code", "name", "lgu_id")  # lgu_id decides lgu_name
MILESTONE_COMMITTED = ("event", "title", "date", "responsible_office", "amount", "status", "verification_status")

PROJECT_STATUSES = ("Not Started", "Ongoing", "Delayed", "Review Required", "Completed")
MILESTONE_STATUSES = ("Pending", "In Progress", "Completed")
VERIFICATION_STATUSES = ("Not Submitted", "Pending Review", "Approved", "Rejected")

_CODE = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,39}$")


class RecordError(ValueError):
    """A field value that is not allowed. `field` names it."""

    def __init__(self, field: str, message: str):
        super().__init__(f"{field}: {message}")
        self.field = field


def _date(field: str, value):
    if value is None:
        return None
    try:
        date.fromisoformat(value)
    except (TypeError, ValueError):
        raise RecordError(field, "must be a date written YYYY-MM-DD")
    if len(value) != 10:
        raise RecordError(field, "must be a date written YYYY-MM-DD")
    return value


def _text(field: str, value, required=True, limit=200):
    if value is None:
        if required:
            raise RecordError(field, "is required")
        return None
    if not isinstance(value, str):
        raise RecordError(field, "must be text")
    if required and not value.strip():
        raise RecordError(field, "is required")
    if len(value) > limit:
        raise RecordError(field, f"must be at most {limit} characters")
    return value  # stored exactly as given: committed values are never reformatted (spec §3.5)


def _choice(field: str, value, options):
    if value not in options:
        raise RecordError(field, f"must be one of: {', '.join(options)}")
    return value


def _amount(field: str, value, required=False):
    if value is None and not required:
        return None
    # Integers only: TALA has always committed amounts as integers (spec §2.5).
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RecordError(field, "must be a whole number of pesos, 0 or more")
    return value


PROJECT_VALIDATORS = {
    "project_code": lambda v: _code(v),
    "name": lambda v: _text("name", v),
    "lgu_id": lambda v: _text("lgu_id", v),
    "value": lambda v: _amount("value", v, required=True),
    "funding_source": lambda v: _text("funding_source", v, required=False),
    "contractor": lambda v: _text("contractor", v, required=False),
    "location": lambda v: _text("location", v, required=False),
    "start_date": lambda v: _date("start_date", v),
    "target_completion": lambda v: _date("target_completion", v),
    "status": lambda v: _choice("status", v, PROJECT_STATUSES),
    "progress": lambda v: _progress(v),
    "description": lambda v: _text("description", v, required=False, limit=2000),
}

MILESTONE_VALIDATORS = {
    "event": lambda v: _text("event", v),
    "title": lambda v: _text("title", v),
    "category": lambda v: _text("category", v, required=False),
    "date": lambda v: _date("date", v),
    "responsible_office": lambda v: _text("responsible_office", v),
    "amount": lambda v: _amount("amount", v),
    "status": lambda v: _choice("status", v, MILESTONE_STATUSES),
    "verification_status": lambda v: _choice("verification_status", v, VERIFICATION_STATUSES),
    "order": lambda v: _order(v),
}


def _code(value):
    if not isinstance(value, str) or not _CODE.match(value):
        raise RecordError("project_code", "must be 3 to 40 capital letters, digits or hyphens, e.g. PRJ-SI-2026-004")
    return value


def _progress(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
        raise RecordError("progress", "must be a whole number from 0 to 100")
    return value


def _order(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise RecordError("order", "must be a whole number, 1 or more")
    return value


def clean(fields: dict, validators: dict) -> dict:
    """Validate the given fields; unknown fields are refused, not ignored."""
    unknown = sorted(set(fields) - set(validators))
    if unknown:
        raise RecordError(unknown[0], "cannot be set")
    return {k: validators[k](v) for k, v in fields.items()}


def check_dates(start, end):
    if start and end and end < start:
        raise RecordError("target_completion", "cannot be before the start date")


def attested(packages: list[dict]) -> list[dict]:
    return [p for p in packages if p.get("stellar_tx")]


def project_locks(project: dict, packages: list[dict]) -> dict:
    """{field: [package codes]} for the project's fields that attested packages commit to."""
    codes = [p.get("package_code") or p["id"] for p in attested(packages) if p.get("project_id") == project["id"]]
    return {f: codes for f in PROJECT_COMMITTED} if codes else {}


def milestone_locks(milestone: dict, packages: list[dict]) -> dict:
    """{field: [package codes]} for the milestone's fields that attested packages commit to."""
    codes = [p.get("package_code") or p["id"] for p in attested(packages) if p.get("milestone_id") == milestone["id"]]
    return {f: codes for f in MILESTONE_COMMITTED} if codes else {}


def changes(current: dict, update: dict) -> dict:
    """{field: (old, new)} for the fields the update actually changes."""
    return {k: (current.get(k), v) for k, v in update.items() if current.get(k) != v}


def refuse_locked(changed: dict, locks: dict) -> None:
    """Raise if any changed field is locked by an attestation."""
    hit = sorted(f for f in changed if f in locks)
    if hit:
        codes = sorted({c for f in hit for c in locks[f]})
        raise RecordError(hit[0], f"is part of the commitment of attested package {', '.join(codes)} and cannot be "
                                  "changed; record a correction as a new package instead")
