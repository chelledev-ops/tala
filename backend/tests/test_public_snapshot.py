"""Snapshots are taken read-only from the public API and reload unchanged."""
import json

import pytest

import public_snapshot as ps
import reconstruct as rc
from study_fixtures import package, project_record

API = "https://tala.example/api"


def _get(responses, seen):
    def get(url):
        seen.append(url)
        return json.dumps(responses[url]).encode()
    return get


def _responses(packages=None):
    pkg = package()
    return {
        f"{API}/packages": packages if packages is not None else [dict(pkg, project_name="x", lgu_name="y")],
        f"{API}/projects/{pkg['project_id']}": project_record(),
    }


def test_snapshot_fetches_only_the_public_read_endpoints():
    seen = []
    snap = ps.take_snapshot(package()["id"], api=API, get=_get(_responses(), seen), now=lambda: "T")
    assert seen == [f"{API}/packages", f"{API}/projects/{package()['project_id']}"]
    assert not any("/verify/" in url for url in seen)
    assert snap["package"] == package()  # joined display fields dropped
    assert [s["fetched_at"] for s in snap["sources"]] == ["T", "T"]


def test_sources_record_the_digest_of_each_response_body():
    seen, responses = [], _responses()
    snap = ps.take_snapshot(package()["id"], api=API, get=_get(responses, seen), now=lambda: "T")
    import hashlib
    for source in snap["sources"]:
        body = json.dumps(responses[source["url"]]).encode()
        assert source["sha256"] == hashlib.sha256(body).hexdigest()
        assert source["bytes"] == len(body)


def test_a_saved_snapshot_reloads_and_reconstructs(tmp_path):
    snap = ps.take_snapshot(package()["id"], api=API, get=_get(_responses(), []), now=lambda: "T")
    path = tmp_path / "snap.json"
    first = ps.save(snap, path)
    assert ps.save(ps.load(path), tmp_path / "again.json") == first
    loaded = ps.load(path)
    result = rc.reconstruct(rc.scope_from_snapshot(loaded["package"], loaded["project_record"]))
    assert result.commitment == package()["stellar_commitment"]


def test_load_refuses_other_json(tmp_path):
    path = tmp_path / "x.json"
    path.write_text("{}")
    with pytest.raises(ValueError):
        ps.load(path)


def test_package_found_by_unique_code():
    assert ps.find_package([package()], "PKG-2026-002")["id"] == package()["id"]


def test_shared_package_code_must_be_given_as_an_id():
    a, b = dict(package(), id="a"), dict(package(), id="b")
    with pytest.raises(LookupError, match="used by 2 packages"):
        ps.find_package([a, b], "PKG-2026-002")
    assert ps.find_package([a, b], "b")["id"] == "b"


def test_unknown_package_is_an_error():
    with pytest.raises(LookupError):
        ps.find_package([package()], "PKG-1999-999")
