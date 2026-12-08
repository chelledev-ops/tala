"""Save the public records a package is built from, so a reconstruction can be repeated.

A verifier who did not create the package needs the same records TALA hashed.
TALA publishes them, read-only and without sign-in:

- GET /api/packages               every package, with its document identifiers
- GET /api/projects/{project_id}  the project, its milestones and its evidence

This module fetches those two responses for one package and keeps them with
the URL, the time and the SHA-256 of each raw response body. A second verifier
can reconstruct from the saved snapshot and get the same bytes, or fetch again
and compare digests to see whether the records changed in between.

It never calls GET /api/verify/...: that endpoint writes an audit-trail entry,
and a reconstruction must not change the system it is checking.
"""
from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime, timezone

DEFAULT_API = "https://talaapp.ph/api"
USER_AGENT = "tala-verification-study"


def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _source(url: str, body: bytes, fetched_at: str) -> dict:
    return {"url": url, "fetched_at": fetched_at, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}


def find_package(packages: list[dict], ref: str) -> dict:
    """Find a package by its id, or by its code when that code is unique.

    Package codes are not guaranteed unique (two live packages share
    PKG-2026-010), so a code that matches more than one package is refused.
    """
    by_id = [p for p in packages if p.get("id") == ref]
    if by_id:
        return by_id[0]
    by_code = [p for p in packages if p.get("package_code") == ref]
    if len(by_code) == 1:
        return by_code[0]
    if by_code:
        ids = ", ".join(p["id"] for p in by_code)
        raise LookupError(f"package code {ref} is used by {len(by_code)} packages ({ids}); give the package id")
    raise LookupError(f"no package {ref}")


def take_snapshot(ref: str, api: str = DEFAULT_API, get=http_get, now=_now) -> dict:
    """Fetch the package list and the package's project record. Read-only."""
    api = api.rstrip("/")
    fetched_at = now()
    packages_url = f"{api}/packages"
    packages_body = get(packages_url)
    package = find_package(json.loads(packages_body), ref)
    for joined in ("project_name", "lgu_name"):
        package.pop(joined, None)

    project_url = f"{api}/projects/{package['project_id']}"
    project_body = get(project_url)
    return {
        "snapshot_format": "tala.study-snapshot.v1",
        "package": package,
        "project_record": json.loads(project_body),
        "sources": [_source(packages_url, packages_body, fetched_at),
                    _source(project_url, project_body, fetched_at)],
    }


def save(snapshot: dict, path) -> str:
    """Write the snapshot as stable, pretty JSON and return its SHA-256."""
    text = json.dumps(snapshot, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    data = text.encode("utf-8")
    with open(path, "wb") as fh:
        fh.write(data)
    return hashlib.sha256(data).hexdigest()


def load(path) -> dict:
    with open(path, "rb") as fh:
        snapshot = json.loads(fh.read().decode("utf-8"))
    if snapshot.get("snapshot_format") != "tala.study-snapshot.v1":
        raise ValueError(f"{path} is not a TALA study snapshot")
    return snapshot
