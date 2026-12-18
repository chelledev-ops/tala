"""Project and milestone validation, and the fields an attestation locks."""
import pytest

import records as rc

PROJECT = {"id": "p1", "project_code": "PRJ-1", "name": "Road", "lgu_id": "l1"}
MILESTONE = {"id": "m1", "project_id": "p1", "event": "Budget Approved"}
ATTESTED = {"id": "k1", "package_code": "PKG-2026-001", "project_id": "p1", "milestone_id": "m1", "stellar_tx": "ab" * 32}
DRAFT = {"id": "k2", "package_code": "PKG-2026-002", "project_id": "p1", "milestone_id": "m1", "stellar_tx": None}


def test_valid_project_fields_pass_unchanged():
    out = rc.clean({"project_code": "PRJ-SI-2026-004", "name": " Bridge ", "value": 1000, "progress": 40,
                    "status": "Ongoing", "start_date": "2026-01-02"}, rc.PROJECT_VALIDATORS)
    assert out["name"] == " Bridge "  # committed values are stored exactly as given


@pytest.mark.parametrize("fields, field", [
    ({"project_code": "prj 1"}, "project_code"),
    ({"name": "  "}, "name"),
    ({"value": -1}, "value"),
    ({"value": 1.5}, "value"),
    ({"progress": 101}, "progress"),
    ({"status": "Done"}, "status"),
    ({"start_date": "18/12/2026"}, "start_date"),
    ({"id": "x"}, "id"),
    ({"lgu_name": "Elsewhere"}, "lgu_name"),
])
def test_bad_project_fields_are_refused(fields, field):
    with pytest.raises(rc.RecordError) as exc:
        rc.clean(fields, rc.PROJECT_VALIDATORS)
    assert exc.value.field == field


def test_milestone_amount_is_a_whole_number_or_none():
    assert rc.clean({"amount": None}, rc.MILESTONE_VALIDATORS) == {"amount": None}
    with pytest.raises(rc.RecordError):
        rc.clean({"amount": 10.5}, rc.MILESTONE_VALIDATORS)
    with pytest.raises(rc.RecordError):
        rc.clean({"amount": True}, rc.MILESTONE_VALIDATORS)


def test_end_date_cannot_precede_start():
    with pytest.raises(rc.RecordError):
        rc.check_dates("2026-05-01", "2026-04-01")
    rc.check_dates("2026-05-01", None)


def test_attested_package_locks_the_committed_fields_only():
    locks = rc.project_locks(PROJECT, [ATTESTED, DRAFT])
    assert set(locks) == set(rc.PROJECT_COMMITTED)
    assert locks["name"] == ["PKG-2026-001"]
    assert "progress" not in locks and "description" not in locks
    assert set(rc.milestone_locks(MILESTONE, [ATTESTED])) == set(rc.MILESTONE_COMMITTED)


def test_draft_packages_lock_nothing():
    assert rc.project_locks(PROJECT, [DRAFT]) == {}
    assert rc.milestone_locks(MILESTONE, [DRAFT]) == {}


def test_a_milestone_is_locked_only_by_packages_scoped_to_it():
    other = dict(MILESTONE, id="m2")
    assert rc.milestone_locks(other, [ATTESTED]) == {}


def test_changing_a_locked_field_is_refused_with_the_package_named():
    locks = rc.project_locks(PROJECT, [ATTESTED])
    changed = rc.changes(PROJECT, {"name": "Bridge", "progress": 50})
    with pytest.raises(rc.RecordError, match="PKG-2026-001"):
        rc.refuse_locked(changed, locks)


def test_unchanged_locked_fields_and_free_fields_are_allowed():
    locks = rc.project_locks(PROJECT, [ATTESTED])
    changed = rc.changes(PROJECT, {"name": "Road", "progress": 50})
    assert changed == {"progress": (None, 50)}
    rc.refuse_locked(changed, locks)
