"""The project and milestone editor through the real FastAPI app, with an in-memory database."""
import os

import pytest

pytest.importorskip("httpx")

from stellar_sdk import Keypair  # noqa: E402

_KP = Keypair.random()
for key, value in {
    "MONGO_URL": "mongodb://localhost:27017", "DB_NAME": "tala_test", "JWT_SECRET": "test-secret-for-the-editor-tests-only",
    "STELLAR_HORIZON_URL": "https://horizon-testnet.stellar.org",
    "STELLAR_NETWORK_PASSPHRASE": "Test SDF Network ; September 2015",
    "STELLAR_PUBLIC_KEY": _KP.public_key, "STELLAR_SECRET_KEY": _KP.secret,
}.items():
    os.environ.setdefault(key, value)

from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import bundle_fixtures as fx  # noqa: E402
import evidence as ev  # noqa: E402
import server  # noqa: E402
from test_two_party_api import _Collection  # noqa: E402


class _DB:
    def __init__(self, attested=True):
        project = dict(fx.PROJECT, lgu_id="l1", value=50_000_000, status="Ongoing", progress=40, description="Road")
        commitment = ev.compute_package_hash(fx.PROJECT, fx.MILESTONE, fx.DOCUMENTS)[1]
        self.lgus = _Collection([{"id": "l1", "name": "Municipality of San Isidro"}, {"id": "l2", "name": "City of Naga"}])
        self.projects = _Collection([project])
        self.milestones = _Collection([dict(fx.MILESTONE, project_id="p1", order=1),
                                       {"id": "m2", "project_id": "p1", "order": 2, "event": "Completion", "title": "Completion",
                                        "date": "2026-12-01", "responsible_office": "Engineering Office", "amount": None,
                                        "status": "Pending", "verification_status": "Not Submitted"}])
        self.packages = _Collection([fx.package(commitment if attested else None, method="memo")])
        self.evidence = _Collection(fx.DOCUMENTS)
        self.audit_trail = _Collection()


@pytest.fixture
def db(monkeypatch):
    fake = _DB()
    monkeypatch.setattr(server, "db", fake)
    return fake


@pytest.fixture
def client():
    return TestClient(server.app)


def _token(role):
    user = {"id": "u1", "email": "admin@example.gov.ph", "name": "Test", "role": role}
    return {"Authorization": f"Bearer {auth.create_access_token(user)}"}


ADMIN = _token(server.ROLE_ADMIN)
REVIEWER = _token(server.ROLE_REVIEWER)
NEW = {"project_code": "PRJ-SI-2026-099", "name": "Drainage Upgrade", "lgu_id": "l2", "value": 1_200_000,
       "status": "Not Started", "progress": 0, "start_date": "2027-01-10", "target_completion": "2027-06-30"}


def test_create_a_project(db, client):
    res = client.post("/api/projects", headers=ADMIN, json=NEW)
    assert res.status_code == 200, res.text
    p = res.json()
    assert p["lgu_name"] == "City of Naga" and p["id"]
    assert db.audit_trail.docs[-1]["action"] == "PROJECT_CREATED"


def test_only_administrators_edit_records(db, client):
    assert client.post("/api/projects", headers=REVIEWER, json=NEW).status_code == 403
    assert client.patch("/api/projects/p1", headers=REVIEWER, json={"progress": 50}).status_code == 403
    assert client.post("/api/projects", json=NEW).status_code == 401


@pytest.mark.parametrize("change, field", [
    ({"project_code": "lower case"}, "project_code"),
    ({"lgu_id": "nope"}, "lgu_id"),
    ({"target_completion": "2026-01-01"}, "target_completion"),
    ({"progress": 140}, "progress"),
])
def test_invalid_projects_are_refused_with_the_field(db, client, change, field):
    res = client.post("/api/projects", headers=ADMIN, json={**NEW, **change})
    assert res.status_code == 422
    assert res.json()["detail"]["field"] == field


def test_project_codes_are_unique(db, client):
    res = client.post("/api/projects", headers=ADMIN, json={**NEW, "project_code": fx.PROJECT["project_code"]})
    assert res.status_code == 409


def test_free_fields_of_an_attested_project_can_change(db, client):
    res = client.patch("/api/projects/p1", headers=ADMIN, json={"progress": 55, "description": "Phase 2 started"})
    assert res.status_code == 200, res.text
    assert db.projects.docs[0]["progress"] == 55
    entry = db.audit_trail.docs[-1]
    assert "progress=40" in entry["previous_state"] and "progress=55" in entry["resulting_state"]


def test_committed_fields_of_an_attested_project_are_locked(db, client):
    res = client.patch("/api/projects/p1", headers=ADMIN, json={"name": "Renamed road"})
    assert res.status_code == 409
    assert "PKG-2026-001" in res.json()["detail"]["message"]
    assert db.projects.docs[0]["name"] == fx.PROJECT["name"]


def test_the_attested_package_still_verifies_after_allowed_edits(db, client):
    client.patch("/api/projects/p1", headers=ADMIN, json={"progress": 90, "contractor": "New contractor"})
    client.patch("/api/milestones/m2", headers=ADMIN, json={"amount": 5_000_000})
    pkg = client.get("/api/packages/pkg-1").json()
    assert pkg["current_sha256"] == pkg["stellar_commitment"]


def test_committed_fields_of_a_draft_project_can_change(db, client, monkeypatch):
    monkeypatch.setattr(server, "db", _DB(attested=False))
    res = client.patch("/api/projects/p1", headers=ADMIN, json={"name": "Renamed before attestation"})
    assert res.status_code == 200


def test_an_attested_milestone_is_locked_but_others_are_not(db, client):
    locked = client.patch("/api/milestones/m1", headers=ADMIN, json={"amount": 1})
    assert locked.status_code == 409
    free = client.patch("/api/milestones/m2", headers=ADMIN, json={"status": "In Progress", "date": "2026-12-05"})
    assert free.status_code == 200, free.text
    assert db.audit_trail.docs[-1]["action"] == "MILESTONE_UPDATED"


def test_add_a_milestone_after_the_last(db, client):
    res = client.post("/api/projects/p1/milestones", headers=ADMIN, json={
        "event": "Final Inspection", "date": "2026-12-20", "responsible_office": "Engineering Office",
        "status": "Pending", "verification_status": "Not Submitted", "amount": 0})
    assert res.status_code == 200, res.text
    assert res.json()["order"] == 3 and res.json()["title"] == "Final Inspection"


def test_locks_are_listed_for_the_editor(db, client):
    res = client.get("/api/projects/p1/locks", headers=ADMIN)
    assert res.status_code == 200
    body = res.json()
    assert set(body["project"]) == {"project_code", "name", "lgu_id"}
    assert body["milestones"]["m2"] == {}
    assert body["milestones"]["m1"]["amount"] == ["PKG-2026-001"]
