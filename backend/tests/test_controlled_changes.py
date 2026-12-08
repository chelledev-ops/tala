"""Every committed field change is detected; a change in record order is not a change."""
import pytest

import controlled_changes as cc
import reconstruct as rc
from study_fixtures import package, project_record


def _snapshot():
    return {"package": package(), "project_record": project_record()}


def _commitment(snapshot):
    return rc.reconstruct(rc.scope_from_snapshot(snapshot["package"], snapshot["project_record"])).commitment


RECORDED = package()["stellar_commitment"]


@pytest.mark.parametrize("key", sorted(cc.MODIFICATIONS))
def test_modification_gives_its_documented_result(key):
    got = _commitment(cc.apply(_snapshot(), key))
    expected = cc.MODIFICATIONS[key].expect
    assert ("MATCH" if got == RECORDED else "MISMATCH") == expected


def test_modifications_never_touch_the_original():
    original = _snapshot()
    for key in cc.MODIFICATIONS:
        cc.apply(original, key)
    assert original == _snapshot()
    assert _commitment(original) == RECORDED


def test_each_mismatch_gives_a_different_commitment():
    seen = {RECORDED}
    for key, m in cc.MODIFICATIONS.items():
        if m.expect == "MISMATCH":
            got = _commitment(cc.apply(_snapshot(), key))
            assert got not in seen, key
            seen.add(got)


def test_dropping_from_a_single_document_package_is_refused():
    snap = _snapshot()
    snap["package"]["document_ids"] = snap["package"]["document_ids"][:1]
    with pytest.raises(ValueError):
        cc.apply(snap, "drop_document")


def test_unknown_modification_is_an_error():
    with pytest.raises(KeyError):
        cc.apply(_snapshot(), "nope")
