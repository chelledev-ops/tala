"""Pin who can call each API route.

The LGU pilot's access controls (lgu-pilot/ACCESS_CONTROLS.md) rely on this
table. A change to it must be made here on purpose, and the pilot's access
review regenerated, rather than slip in with an unrelated edit.
"""
import pytest

import access_matrix as am

ADMIN, REVIEWER, AUDITOR = "LGU Administrator", "LGU Reviewer", "Auditor"
STAFF = (ADMIN, REVIEWER, AUDITOR)

EXPECTED = {
    "GET /api/": am.PUBLIC,
    "POST /api/auth/login": am.PUBLIC,
    "GET /api/auth/me": am.SIGNED_IN,
    "GET /api/lgus": am.PUBLIC,
    "GET /api/dashboard/stats": am.PUBLIC,
    "GET /api/projects": am.PUBLIC,
    "GET /api/projects/{project_id}": am.PUBLIC,
    "GET /api/packages": am.PUBLIC,
    "GET /api/packages/{package_id}": am.PUBLIC,
    "GET /api/verify/{project_id}/{package_id}": am.PUBLIC,
    "POST /api/pilot": am.PUBLIC,
    "GET /api/evidence/{evidence_id}/download": am.SIGNED_IN,
    "POST /api/milestones/{milestone_id}/evidence": (ADMIN,),
    "POST /api/packages": (ADMIN,),
    "POST /api/projects": (ADMIN,),
    "GET /api/two-party/config": am.PUBLIC,
    "GET /api/two-party/pending": (REVIEWER,),
    "PATCH /api/projects/{project_id}": (ADMIN,),
    "GET /api/projects/{project_id}/locks": (ADMIN,),
    "POST /api/projects/{project_id}/milestones": (ADMIN,),
    "PATCH /api/milestones/{milestone_id}": (ADMIN,),
    "POST /api/packages/{package_id}/attest": (ADMIN,),
    "POST /api/packages/{package_id}/two-party/prepare": (ADMIN,),
    "POST /api/packages/{package_id}/two-party/cosign": (REVIEWER,),
    "POST /api/demo/tamper/{package_id}": (ADMIN,),
    "POST /api/demo/restore/{package_id}": (ADMIN,),
    "GET /api/pilot": (ADMIN,),
    "POST /api/evidence/{evidence_id}/review": (REVIEWER,),
    "GET /api/audit": STAFF,
    "GET /api/packages/{package_id}/bundle": STAFF,
}


@pytest.fixture(scope="module")
def routes():
    return am.by_key(am.load_app())


def test_every_route_is_listed(routes):
    assert sorted(routes) == sorted(EXPECTED)


@pytest.mark.parametrize("key", sorted(EXPECTED))
def test_route_access(routes, key):
    want = EXPECTED[key]
    got = routes[key]
    if isinstance(want, tuple):
        assert (got.access, got.roles) == ("roles", want)
    else:
        assert got.access == want


def test_allows():
    attest = am.RouteAccess("POST", "/x", "roles", (ADMIN,))
    assert attest.allows(ADMIN)
    assert not attest.allows(REVIEWER)
    assert not attest.allows(None)
    signed_in = am.RouteAccess("GET", "/y", am.SIGNED_IN)
    assert signed_in.allows(AUDITOR) and not signed_in.allows("public")
    assert am.RouteAccess("GET", "/z", am.PUBLIC).allows(None)
