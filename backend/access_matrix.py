"""Who can call each TALA API route, read from the code.

Every route either has no sign-in dependency (public), depends on
``auth.get_current_user`` (any signed-in staff account), or depends on a
``auth.require_roles(...)`` dependency, which carries the roles it lets in.
This module walks the FastAPI app and reports that for every route, so the
access a pilot relies on can be reviewed and pinned by tests instead of read
off the source by hand.

    python access_matrix.py            # markdown table of every route
"""
from __future__ import annotations

from dataclasses import dataclass

import auth

PUBLIC = "public"
SIGNED_IN = "signed-in"


@dataclass(frozen=True)
class RouteAccess:
    method: str
    path: str
    access: str  # PUBLIC, SIGNED_IN, or "roles"
    roles: tuple[str, ...] = ()

    @property
    def key(self) -> str:
        return f"{self.method} {self.path}"

    def allows(self, role: str | None) -> bool:
        """Whether a caller with ``role`` gets past the route's access check.

        ``None`` or ``"public"`` stands for a caller with no account.
        """
        if self.access == PUBLIC:
            return True
        if role in (None, PUBLIC):
            return False
        if self.access == SIGNED_IN:
            return True
        return role in self.roles

    def describe(self) -> str:
        if self.access == PUBLIC:
            return "anyone"
        if self.access == SIGNED_IN:
            return "any signed-in staff"
        return ", ".join(self.roles)


def _access_of(dependant) -> tuple[str, tuple[str, ...]]:
    """The strictest check among a route's dependencies, searched recursively."""
    found: tuple[str, tuple[str, ...]] = (PUBLIC, ())
    stack = list(dependant.dependencies)
    while stack:
        dep = stack.pop()
        roles = getattr(dep.call, "allowed_roles", None)
        if roles is not None:
            return ("roles", tuple(roles))
        if dep.call is auth.get_current_user:
            found = (SIGNED_IN, ())
        stack.extend(dep.dependencies)
    return found


def route_access(app) -> list[RouteAccess]:
    """One entry per (method, path) of the app's API routes, sorted by path."""
    from fastapi.routing import APIRoute

    rows = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        access, roles = _access_of(route.dependant)
        for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
            rows.append(RouteAccess(method, route.path, access, roles))
    return sorted(rows, key=lambda r: (r.path, r.method))


def by_key(app) -> dict[str, RouteAccess]:
    return {r.key: r for r in route_access(app)}


def markdown(rows: list[RouteAccess]) -> str:
    lines = ["| Route | Who can call it |", "|---|---|"]
    lines += [f"| `{r.key}` | {r.describe()} |" for r in rows]
    return "\n".join(lines) + "\n"


def load_app():
    """Import the TALA app for inspection only.

    Importing server.py needs its configuration. Anything missing is filled
    with placeholders: a throwaway Testnet keypair and a database URL that is
    never contacted, since listing routes opens no connection.
    """
    import os

    if not os.environ.get("STELLAR_SECRET_KEY"):
        from stellar_sdk import Keypair

        kp = Keypair.random()
        os.environ["STELLAR_SECRET_KEY"] = kp.secret
        os.environ["STELLAR_PUBLIC_KEY"] = kp.public_key
    for key, value in {
        "MONGO_URL": "mongodb://localhost:27017", "DB_NAME": "tala_inspect",
        "JWT_SECRET": "inspection-only",
        "STELLAR_HORIZON_URL": "https://horizon-testnet.stellar.org",
        "STELLAR_NETWORK_PASSPHRASE": "Test SDF Network ; September 2015",
    }.items():
        os.environ.setdefault(key, value)
    import server

    return server.app


if __name__ == "__main__":
    print(markdown(route_access(load_app())), end="")
