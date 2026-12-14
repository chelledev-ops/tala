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
