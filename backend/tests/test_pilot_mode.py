"""TALA_PILOT_MODE switches off what a pilot must not have (lgu-pilot/ACCESS_CONTROLS.md)."""
import pytest

from test_bundle_endpoint import _token, client, db  # noqa: F401  (fixtures)
import server


@pytest.fixture
def pilot(monkeypatch):
    monkeypatch.setenv("TALA_PILOT_MODE", "1")


@pytest.mark.parametrize("value,expected", [
    ("1", True), ("true", True), ("YES", True), (" on ", True),
    ("", False), ("0", False), ("false", False), ("pilot", False),
])
def test_pilot_mode_setting(monkeypatch, value, expected):
    monkeypatch.setenv("TALA_PILOT_MODE", value)
    assert server.pilot_mode() is expected


def test_pilot_mode_is_off_by_default(monkeypatch):
    monkeypatch.delenv("TALA_PILOT_MODE", raising=False)
    assert server.pilot_mode() is False


@pytest.mark.parametrize("action", ["tamper", "restore"])
def test_demo_controls_are_refused_in_pilot_mode(pilot, db, client, action):
    names = [d["name"] for d in db.evidence.docs]
    res = client.post(f"/api/demo/{action}/pkg-1", headers=_token(server.ROLE_ADMIN))
    assert res.status_code == 404
    assert res.json()["detail"] == "Demo controls are off in pilot mode"
    assert [d["name"] for d in db.evidence.docs] == names
    assert db.audit_trail.docs == []


def _draft(db):
    pkg = db.packages.docs[0]
    for key in ("stellar_tx", "stellar_commitment", "stellar_method", "stellar_ledger"):
        pkg.pop(key, None)
    pkg["status"] = "Draft"
    return pkg


def test_unapproved_documents_helper():
    pkg = {"document_ids": ["a", "b", "c", "gone"]}
    docs = [{"id": "a", "status": "Approved"}, {"id": "b", "status": "Submitted"},
            {"id": "c", "status": "Rejected"}]
    assert server.unapproved_documents(pkg, docs) == ["b", "c", "gone"]


def test_attestation_waits_for_review_in_pilot_mode(pilot, db, client, monkeypatch):
    _draft(db)  # d3 in the fixture is still Submitted
    called = []
    monkeypatch.setattr(server.ss, "contract_enabled", lambda: False)
    monkeypatch.setattr(server.ss, "anchor_commitment", lambda h: called.append(h))
    res = client.post("/api/packages/pkg-1/attest", headers=_token(server.ROLE_ADMIN))
    assert res.status_code == 409
    assert "not approved: d3" in res.json()["detail"]
    assert called == []
    assert db.audit_trail.docs == []


def test_outside_pilot_mode_attestation_is_unchanged(db, client, monkeypatch):
    monkeypatch.delenv("TALA_PILOT_MODE", raising=False)
    _draft(db)

    async def update_one(*_a, **_k):
        return None

    async def update_many(*_a, **_k):
        return None

    monkeypatch.setattr(db.packages, "update_one", update_one, raising=False)
    monkeypatch.setattr(db.evidence, "update_many", update_many, raising=False)
    monkeypatch.setattr(server.ss, "contract_enabled", lambda: False)
    monkeypatch.setattr(server.ss, "anchor_commitment", lambda h: {
        "tx_hash": "cd" * 32, "ledger": 1, "explorer_url": "e", "horizon_url": "h"})
    res = client.post("/api/packages/pkg-1/attest", headers=_token(server.ROLE_ADMIN))
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "Attested"


@pytest.mark.parametrize("on", [True, False])
def test_packages_are_marked_demo_only_outside_pilot_mode(db, client, monkeypatch, on):
    monkeypatch.setenv("TALA_PILOT_MODE", "1" if on else "0")
    for doc in db.evidence.docs:  # uploaded documents carry their project and milestone
        doc.update(project_id="p1", milestone_id="m1")
    res = client.post("/api/packages", json={"project_id": "p1", "milestone_id": "m1"},
                      headers=_token(server.ROLE_ADMIN))
    assert res.status_code == 200, res.text
    assert res.json()["is_demo"] is (not on)


@pytest.mark.parametrize("on", [True, False])
def test_status_reports_pilot_mode(client, monkeypatch, on):
    monkeypatch.setenv("TALA_PILOT_MODE", "1" if on else "")
    assert client.get("/api/").json()["pilot_mode"] is on
