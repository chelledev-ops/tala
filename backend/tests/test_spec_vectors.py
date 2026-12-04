"""The published canonicalization spec (spec/canonicalization/v1.md) and TALA agree.

Every test vector must be reproduced exactly by the production implementation
(evidence.py) and by the standalone reference implementation in spec/reference.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

import evidence as ev

REPO = Path(__file__).resolve().parents[2]
SPEC = REPO / "spec"
VECTORS = sorted((SPEC / "canonicalization" / "vectors" / "v1").glob("*.json"))


def _load_reference():
    path = SPEC / "reference" / "tala_canonical.py"
    spec = importlib.util.spec_from_file_location("tala_canonical", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ref = _load_reference()


def _vector(name: str) -> dict:
    return json.loads((SPEC / "canonicalization" / "vectors" / "v1" / f"{name}.json").read_text(encoding="utf-8"))


def test_vectors_exist():
    assert len(VECTORS) >= 16


@pytest.mark.parametrize("path", VECTORS, ids=lambda p: p.stem)
def test_production_implementation_matches_vector(path):
    v = json.loads(path.read_text(encoding="utf-8"))
    inp = v["input"]
    assert ev.build_package_payload(inp["project"], inp["milestone"], inp["documents"]) == v["payload"]
    canonical, commitment = ev.compute_package_hash(inp["project"], inp["milestone"], inp["documents"])
    assert canonical == v["canonical"]
    assert commitment == v["canonical_sha256"]
    assert ev.commitment_of(v["canonical"].encode("utf-8")) == v["canonical_sha256"]


@pytest.mark.parametrize("path", VECTORS, ids=lambda p: p.stem)
def test_reference_implementation_matches_vector(path):
    assert ref.check_vector(json.loads(path.read_text(encoding="utf-8"))) == []


def test_vectors_record_the_spec_version():
    for path in VECTORS:
        assert json.loads(path.read_text(encoding="utf-8"))["spec_version"] == ev.CANONICALIZATION_SPEC_VERSION


def test_spec_document_states_the_same_version():
    text = (SPEC / "canonicalization" / "v1.md").read_text(encoding="utf-8")
    assert f"**Version {ev.CANONICALIZATION_SPEC_VERSION}**" in text
    assert ref.SPEC_VERSION == ev.CANONICALIZATION_SPEC_VERSION
    assert ref.SCHEMA == ev.PAYLOAD_SCHEMA and ref.NETWORK == ev.PAYLOAD_NETWORK


def test_vectors_are_up_to_date_with_the_generator():
    result = subprocess.run(
        [sys.executable, str(SPEC / "tools" / "generate_vectors.py"), "--check"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_equivalent_inputs_share_a_commitment():
    base = _vector("02-milestone-scope")["canonical_sha256"]
    assert _vector("05-extra-fields-ignored")["canonical_sha256"] == base
    assert _vector("12-input-order-ignored")["canonical_sha256"] == base


def test_changes_change_the_commitment():
    base = _vector("02-milestone-scope")["canonical_sha256"]
    for name in ("10-float-amounts", "15-tampered-name", "16-tampered-file-digest"):
        assert _vector(name)["canonical_sha256"] != base, name
    assert _vector("06-non-ascii")["canonical_sha256"] != _vector("08-unicode-not-normalized")["canonical_sha256"]


def test_reference_rejects_values_the_spec_forbids():
    with pytest.raises(ValueError):
        ref.encode(float("nan"))
    with pytest.raises(ValueError):
        ref.encode(float("inf"))
    with pytest.raises(ValueError):
        ref.encode("\ud800")


def test_bundle_spec_matches_the_exporter():
    import bundle
    import bundle_verify

    text = (SPEC / "bundle" / "v1.md").read_text(encoding="utf-8")
    assert f"**Version {bundle.BUNDLE_FORMAT_VERSION}**" in text
    assert f'"format": "{bundle.BUNDLE_FORMAT}"' in text
    assert bundle_verify.BUNDLE_FORMAT == bundle.BUNDLE_FORMAT
    assert bundle_verify.PAYLOAD_SCHEMA == ev.PAYLOAD_SCHEMA
    for status in (bundle.FILE_INCLUDED, bundle.FILE_NOT_STORED, bundle.FILE_UNAVAILABLE, bundle.FILE_DIGEST_MISMATCH):
        assert f"`{status}`" in text


def test_spec_index_lists_every_spec():
    index = (SPEC / "README.md").read_text(encoding="utf-8")
    for doc in sorted(SPEC.glob("*/v*.md")):
        assert f"({doc.parent.name}/{doc.name})" in index


def test_example_bundle_is_up_to_date_and_verifies():
    result = subprocess.run(
        [sys.executable, str(SPEC / "tools" / "generate_example_bundle.py"), "--check"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    folder = SPEC / "bundle" / "example" / "tala-bundle-PKG-EXAMPLE-001"
    run = subprocess.run([sys.executable, str(folder / "verify.py")], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "Result: VERIFIED" in run.stdout
