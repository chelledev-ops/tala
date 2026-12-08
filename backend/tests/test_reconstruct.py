"""Rebuilding a package from its records gives the commitment that was attested."""
import random

import reconstruct as rc
from study_fixtures import clone, package, project_record


def test_unchanged_package_reproduces_its_recorded_commitment():
    pkg = package()
    result = rc.reconstruct(rc.scope_from_snapshot(pkg, project_record()))
    assert result.error is None
    assert result.commitment == pkg["stellar_commitment"]


def test_evidence_py_and_the_reference_implementation_agree():
    result = rc.reconstruct(rc.scope_from_snapshot(package(), project_record()))
    assert result.implementations_agree
    assert result.reference_commitment == result.commitment


def test_record_order_in_the_snapshot_does_not_matter():
    record = project_record()
    expected = rc.reconstruct(rc.scope_from_snapshot(package(), record)).commitment
    for seed in range(5):
        shuffled = clone(record)
        random.Random(seed).shuffle(shuffled["evidence"])
        pkg = package()
        random.Random(seed).shuffle(pkg["document_ids"])
        assert rc.reconstruct(rc.scope_from_snapshot(pkg, shuffled)).commitment == expected


def test_reconstruction_is_repeatable():
    first = rc.reconstruct(rc.scope_from_snapshot(package(), project_record()))
    second = rc.reconstruct(rc.scope_from_snapshot(package(), project_record()))
    assert first.canonical == second.canonical


def test_missing_document_records_are_reported_not_hashed():
    record = project_record()
    dropped = record["evidence"].pop(0)["id"]
    scope = rc.scope_from_snapshot(package(), record)
    assert scope.missing_document_ids == [dropped]
    result = rc.reconstruct(scope)
    assert result.commitment is None
    assert result.error == "missing 1 of 4 document records"


def test_unlisted_evidence_in_the_project_is_ignored():
    record = project_record()
    extra = clone(record["evidence"][0])
    extra["id"] = "not-in-the-package"
    record["evidence"].append(extra)
    assert rc.reconstruct(rc.scope_from_snapshot(package(), record)).commitment == package()["stellar_commitment"]


def test_a_snapshot_of_another_project_is_not_used():
    record = project_record()
    record["project"]["id"] = "some-other-project"
    result = rc.reconstruct(rc.scope_from_snapshot(package(), record))
    assert result.error.startswith("missing project record")


def test_a_milestone_package_needs_its_milestone():
    pkg = package()
    pkg["milestone_id"] = "milestone-not-in-snapshot"
    result = rc.reconstruct(rc.scope_from_snapshot(pkg, project_record()))
    assert result.error == "missing milestone milestone-not-in-snapshot"


def test_a_milestone_package_uses_the_milestone_fields():
    record = project_record()
    pkg = package()
    pkg["milestone_id"] = record["milestones"][0]["id"]
    with_milestone = rc.reconstruct(rc.scope_from_snapshot(pkg, record))
    assert with_milestone.implementations_agree
    assert with_milestone.commitment != package()["stellar_commitment"]
    assert b'"milestone":{"amount":' in with_milestone.canonical
