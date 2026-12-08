"""/verify says when a package's document records are gone, and counts what was committed."""
import pytest

from test_bundle_endpoint import client, db  # noqa: F401  (fixtures)
import server


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    def unreachable(*_a, **_k):
        raise ConnectionError("no network in tests")
    monkeypatch.setattr(server.ss, "read_contract_attestation", unreachable)
    monkeypatch.setattr(server.ss, "fetch_onchain_commitment", unreachable)


def test_complete_package_verifies_with_no_missing_records(db, client):
    body = client.get("/api/verify/p1/pkg-1").json()
    assert body["result"] == "VERIFIED"
    assert body["document_count"] == 3
    assert body["missing_document_ids"] == []


def test_deleted_document_record_is_named_and_still_counted(db, client):
    db.evidence.docs = [d for d in db.evidence.docs if d["id"] != "d3"]
    body = client.get("/api/verify/p1/pkg-1").json()
    assert body["result"] == "TAMPERED"
    assert body["document_count"] == 3  # committed, not found
    assert body["missing_document_ids"] == ["d3"]


def test_missing_records_helper_keeps_committed_order():
    pkg = {"document_ids": ["z", "a", "m"]}
    assert server.missing_records(pkg, [{"id": "a"}]) == ["z", "m"]
