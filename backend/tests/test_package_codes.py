"""Package codes identify exactly one package (two live packages once shared PKG-2026-010)."""
import pytest

from test_bundle_endpoint import _DB, _token, client, db  # noqa: F401  (fixtures)
import bundle_fixtures as fx
import server


@pytest.mark.parametrize("existing, expected", [
    ([], "PKG-2026-001"),
    (["PKG-2026-001", "PKG-2026-002"], "PKG-2026-003"),
    # Count-based numbering gave 010 again after a deletion; the highest code wins instead.
    (["PKG-2026-001", "PKG-2026-009", "PKG-2026-010"], "PKG-2026-011"),
    (["PKG-2026-010", None, "custom-code", "PKG-2026-0x1"], "PKG-2026-011"),
    (["PKG-2026-999"], "PKG-2026-1000"),
])
def test_next_package_code(existing, expected):
    assert server.next_package_code(existing) == expected


@pytest.fixture(autouse=True)
def _evidence_in_project(db):
    for doc in db.evidence.docs:
        doc["project_id"] = fx.PROJECT["id"]


def _create(client, **body):
    return client.post("/api/packages", headers=_token(server.ROLE_ADMIN),
                       json={"project_id": fx.PROJECT["id"], **body})


def test_new_package_gets_a_code_after_the_highest(db, client):
    db.packages.docs[0]["package_code"] = "PKG-2026-010"
    res = _create(client)
    assert res.status_code == 200, res.text
    assert res.json()["package_code"] == "PKG-2026-011"


def test_explicit_code_already_in_use_is_refused(db, client):
    res = _create(client, package_code=db.packages.docs[0]["package_code"])
    assert res.status_code == 409
    assert len(db.packages.docs) == 1
