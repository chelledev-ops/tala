"""Evidence bundle export against a running TALA backend (skipped without one; see conftest.py)."""
import io
import zipfile

import pytest
import requests

import bundle_verify as bv
from conftest import API, AUDITOR, requires_live_backend

pytestmark = requires_live_backend


@pytest.fixture(scope="module")
def s():
    return requests.Session()


@pytest.fixture(scope="module")
def auditor(s):
    r = s.post(f"{API}/auth/login", json=AUDITOR, timeout=20)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def attested(s):
    pkgs = s.get(f"{API}/packages", timeout=20).json()
    pkg = next((p for p in pkgs if p.get("stellar_tx")), None)
    if pkg is None:
        pytest.skip("no attested package on this backend")
    return pkg


def test_bundle_requires_sign_in(s, attested):
    assert s.get(f"{API}/packages/{attested['id']}/bundle", timeout=30).status_code == 401


def test_auditor_exports_a_bundle_that_checks_out(s, auditor, attested):
    r = s.get(f"{API}/packages/{attested['id']}/bundle", headers=auditor, timeout=60)
    assert r.status_code == 200, r.text
    assert r.headers["Content-Type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        files = {i.filename.split("/", 1)[1]: zf.read(i) for i in zf.infolist()}
    report = bv.Report()
    index = bv.verify_files(files, report)
    # A deliberately tampered demo package fails the commitment check; everything else must pass.
    failed = [m for ok, m in report.checks if not ok]
    if index["commitment"]["matches"]:
        assert failed == []
        assert bv.result_of(report, index) == "VERIFIED"
    else:
        assert failed == ["manifest SHA-256 equals the commitment recorded on Stellar"]
    assert index["stellar"]["tx_hash"] == attested["stellar_tx"]


def test_export_appears_in_the_audit_trail(s, auditor, attested):
    s.get(f"{API}/packages/{attested['id']}/bundle", headers=auditor, timeout=60)
    trail = s.get(f"{API}/audit", params={"project_id": attested["project_id"]}, headers=auditor, timeout=20).json()
    assert any(e["action"] == "EVIDENCE_BUNDLE_EXPORTED" and e["package_id"] == attested["id"] for e in trail)
