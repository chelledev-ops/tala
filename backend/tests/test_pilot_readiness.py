"""pilot_readiness.py: pilot roles checked against route access."""
import pytest

import access_matrix as am
import pilot_readiness as pr

ROUTES = {r.key: r for r in [
    am.RouteAccess("POST", "/upload", "roles", ("Admin",)),
    am.RouteAccess("POST", "/review", "roles", ("Reviewer",)),
    am.RouteAccess("GET", "/download", am.SIGNED_IN),
    am.RouteAccess("GET", "/verify", am.PUBLIC),
]}


def _outcomes(roles):
    return {(f.role, f.action): f.outcome for f in pr.review(roles, ROUTES)}


def test_needs_ok_denied_and_missing():
    roles = [{"id": "r", "name": "R", "system_role": "Reviewer", "needs": [
        {"action": "review", "route": "POST /review"},
        {"action": "upload", "route": "POST /upload"},
        {"action": "edit project", "route": None},
        {"action": "gone", "route": "DELETE /nowhere"},
    ]}]
    got = _outcomes(roles)
    assert got[("R", "review")] == pr.OK
    assert got[("R", "upload")] == pr.DENIED
    assert got[("R", "edit project")] == pr.MISSING
    assert got[("R", "gone")] == pr.MISSING


def test_must_not_flags_exposed_routes():
    roles = [{"id": "s", "name": "S", "system_role": "Admin",
              "must_not": ["POST /review", "GET /download"]}]
    got = _outcomes(roles)
    assert got[("S", "POST /review")] == pr.OK
    assert got[("S", "GET /download")] == pr.EXPOSED


def test_public_role_is_refused_signed_in_routes():
    roles = [{"id": "p", "name": "P", "system_role": "public",
              "needs": [{"action": "verify", "route": "GET /verify"}],
              "must_not": ["GET /download"]}]
    got = _outcomes(roles)
    assert got[("P", "verify")] == pr.OK
    assert got[("P", "GET /download")] == pr.OK


def test_role_without_account_is_denied_and_never_exposed():
    roles = [{"id": "e", "name": "E", "system_role": None,
              "needs": [{"action": "verify", "route": "POST /upload"}],
              "must_not": ["POST /upload"]}]
    got = _outcomes(roles)
    assert got[("E", "verify")] == pr.DENIED
    assert got[("E", "POST /upload")] == pr.OK


def test_unknown_must_not_route_is_an_error():
    with pytest.raises(ValueError, match="unknown route"):
        pr.review([{"id": "x", "name": "X", "system_role": "Admin", "must_not": ["GET /typo"]}], ROUTES)


def test_shared_accounts():
    roles = [{"id": "a", "name": "A", "system_role": "Admin"},
             {"id": "b", "name": "B", "system_role": "Admin"},
             {"id": "c", "name": "C", "system_role": "public"},
             {"id": "d", "name": "D", "system_role": "public"}]
    assert pr.shared_accounts(roles) == {"Admin": ["A", "B"]}


def test_pilot_roles_file_matches_the_app():
    """Every route roles.json names exists in TALA."""
    routes = am.by_key(am.load_app())
    roles = pr.load_roles()
    assert {r["id"] for r in roles} >= {
        "project_encoder", "evidence_submitter", "reviewer",
        "verifier_staff", "verifier_public", "system_administrator"}
    for role in roles:
        for need in role.get("needs", []):
            assert need["route"] is None or need["route"] in routes, need
    pr.review(roles, routes)  # raises on an unknown must_not route


def test_access_review_is_up_to_date():
    assert pr.main(["--check"]) == 0
