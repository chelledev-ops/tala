"""GET /api/packages/{id}/bundle through the real FastAPI app, with an in-memory database.

No MongoDB, S3 or Stellar access: the collections and object storage are
replaced by small fakes, so this runs in CI next to the unit tests.
"""
import io
import json
import os
import zipfile

import pytest

pytest.importorskip("httpx")

from stellar_sdk import Keypair  # noqa: E402

_KP = Keypair.random()
for key, value in {
    "MONGO_URL": "mongodb://localhost:27017", "DB_NAME": "tala_test", "JWT_SECRET": "test-secret-for-the-bundle-endpoint-tests-only",
    "STELLAR_HORIZON_URL": "https://horizon-testnet.stellar.org",
    "STELLAR_NETWORK_PASSPHRASE": "Test SDF Network ; September 2015",
    "STELLAR_PUBLIC_KEY": _KP.public_key, "STELLAR_SECRET_KEY": _KP.secret,
}.items():
    os.environ.setdefault(key, value)

from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import bundle_fixtures as fx  # noqa: E402
import bundle_verify as bv  # noqa: E402
import evidence as ev  # noqa: E402
import server  # noqa: E402


def _matches(doc: dict, query: dict) -> bool:
    for key, cond in query.items():
        if isinstance(cond, dict) and "$in" in cond:
            if doc.get(key) not in cond["$in"]:
                return False
        elif doc.get(key) != cond:
            return False
    return True


class _Cursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, *_args):
        return self

    async def to_list(self, _n):
        return [dict(d) for d in self.docs]


class _Collection:
    def __init__(self, docs=()):
        self.docs = [dict(d) for d in docs]

    async def find_one(self, query, _projection=None):
        return next((dict(d) for d in self.docs if _matches(d, query)), None)

    def find(self, query, _projection=None):
        return _Cursor([d for d in self.docs if _matches(d, query)])

    async def insert_one(self, doc):
        self.docs.append(dict(doc))


class _DB:
    def __init__(self, package):
        self.packages = _Collection([package])
        self.projects = _Collection([fx.PROJECT])
        self.milestones = _Collection([fx.MILESTONE])
        self.evidence = _Collection(fx.DOCUMENTS)
        self.audit_trail = _Collection()


STORED = {"tala/evidence/p1/a.pdf": fx.FILE_A, "tala/evidence/p1/b.png": fx.FILE_B}


@pytest.fixture
def db(monkeypatch):
    commitment = ev.compute_package_hash(fx.PROJECT, fx.MILESTONE, fx.DOCUMENTS)[1]
    fake = _DB(fx.package(commitment))
    monkeypatch.setattr(server, "db", fake)

    def get_object(path):
        if path not in STORED:
            raise FileNotFoundError(path)
        return STORED[path], "application/octet-stream"

    monkeypatch.setattr(server.storage, "get_object", get_object)
    return fake


@pytest.fixture
def client():
    return TestClient(server.app)


def _token(role: str) -> dict:
    user = {"id": "u1", "email": f"{role.split()[-1].lower()}@example.gov.ph", "name": "Test", "role": role}
    return {"Authorization": f"Bearer {auth.create_access_token(user)}"}


@pytest.mark.parametrize("role", [server.ROLE_ADMIN, server.ROLE_REVIEWER, server.ROLE_AUDITOR])
def test_staff_can_export_a_verifiable_bundle(db, client, role):
    res = client.get("/api/packages/pkg-1/bundle", headers=_token(role))
    assert res.status_code == 200, res.text
    assert res.headers["content-type"] == "application/zip"
    assert res.headers["content-disposition"] == 'attachment; filename="tala-bundle-PKG-2026-001.zip"'
    assert res.headers["cache-control"] == "no-store"
    with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
        files = {i.filename.split("/", 1)[1]: zf.read(i) for i in zf.infolist()}
    report = bv.Report()
    index = bv.verify_files(files, report)
    assert bv.result_of(report, index) == "VERIFIED"
    assert files["documents/d1.pdf"] == fx.FILE_A
    assert index["export"]["exported_by"]["role"] == role


def test_export_is_audited(db, client):
    client.get("/api/packages/pkg-1/bundle", headers=_token(server.ROLE_AUDITOR))
    [entry] = db.audit_trail.docs
    assert entry["action"] == "EVIDENCE_BUNDLE_EXPORTED"
    assert entry["role"] == server.ROLE_AUDITOR
    assert entry["package_id"] == "pkg-1"
    assert entry["resulting_state"].startswith("2/3 files, ")


def test_anonymous_and_unknown_roles_are_refused(db, client):
    assert client.get("/api/packages/pkg-1/bundle").status_code == 401
    assert client.get("/api/packages/pkg-1/bundle", headers=_token("Public User")).status_code == 403
    assert db.audit_trail.docs == []


def test_unknown_package_is_404(db, client):
    res = client.get("/api/packages/nope/bundle", headers=_token(server.ROLE_ADMIN))
    assert res.status_code == 404


def test_unreadable_files_are_marked_not_fatal(db, client, monkeypatch):
    monkeypatch.delitem(STORED, "tala/evidence/p1/a.pdf")
    res = client.get("/api/packages/pkg-1/bundle", headers=_token(server.ROLE_ADMIN))
    assert res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
        index = json.loads(zf.read("tala-bundle-PKG-2026-001/bundle.json"))
    by_id = {d["document_id"]: d for d in index["documents"]}
    assert by_id["d1"]["file_status"] == "unavailable"
    assert by_id["d2"]["file_status"] == "included"


def test_browsers_can_read_the_bundle_file_name(db, client):
    origin = os.environ.get("CORS_ORIGINS", "*").split(",")[0]
    origin = "http://localhost:3000" if origin == "*" else origin
    res = client.get("/api/packages/pkg-1/bundle",
                     headers={**_token(server.ROLE_ADMIN), "Origin": origin})
    assert "content-disposition" in res.headers.get("access-control-expose-headers", "").lower()
