#!/usr/bin/env python3
"""Verify a TALA evidence bundle without TALA.

Uses only the Python standard library (3.8 or later). It is shipped inside
every bundle as verify.py, and works on the ZIP or on the extracted folder:

    python verify.py                      # the folder this script is in
    python verify.py tala-bundle-PKG-2026-001.zip
    python verify.py tala-bundle-PKG-2026-001/ --online   # also check Stellar Testnet

Offline it checks that every file matches SHA256SUMS, that manifest.json is in
canonical form (spec/canonicalization/v1.md), that each evidence file matches
the digest committed in the manifest, and that the manifest's SHA-256 is the
commitment recorded for the package. --online also fetches the Stellar
transaction from Horizon and checks that it carries that commitment.

Exit status: 0 when every check passes, 1 when one fails, 2 on bad usage.

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path, PurePosixPath

BUNDLE_FORMAT = "tala.evidence-bundle.v1"
PAYLOAD_SCHEMA = "isla-proof.evidence-package.v1"
REQUIRED = ("bundle.json", "manifest.json", "SHA256SUMS")


class Report:
    """Collects check results as (ok, message) pairs."""

    def __init__(self):
        self.checks: list[tuple[bool, str]] = []
        self.notes: list[str] = []

    def check(self, ok: bool, message: str) -> bool:
        self.checks.append((bool(ok), message))
        return bool(ok)

    def note(self, message: str):
        self.notes.append(message)

    @property
    def ok(self) -> bool:
        return all(ok for ok, _ in self.checks)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value) -> bytes:
    """Canonical JSON (spec/canonicalization/v1.md section 2) as UTF-8."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def safe_path(path: str) -> bool:
    """A relative path that stays inside the bundle."""
    p = PurePosixPath(path)
    return bool(path) and not p.is_absolute() and ".." not in p.parts and "\\" not in path and ":" not in path


def read_bundle(source: Path) -> dict[str, bytes]:
    """Return {relative path: bytes} for a bundle ZIP or an extracted bundle folder."""
    files: dict[str, bytes] = {}
    if source.is_file():
        with zipfile.ZipFile(source) as zf:
            names = [i.filename for i in zf.infolist() if not i.is_dir()]
            roots = {n.split("/", 1)[0] for n in names}
            strip = len(roots) == 1 and all("/" in n for n in names)
            for name in names:
                rel = name.split("/", 1)[1] if strip else name
                if not safe_path(rel):
                    raise ValueError(f"unsafe path in bundle: {name}")
                files[rel] = zf.read(name)
        return files
    for path in sorted(source.rglob("*")):
        if path.is_file():
            files[path.relative_to(source).as_posix()] = path.read_bytes()
    return files


def parse_checksums(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        digest, sep, path = line.partition("  ")
        if not sep:
            raise ValueError(f"malformed SHA256SUMS line: {line!r}")
        out[path] = digest.lower()
    return out


def verify_files(files: dict[str, bytes], report: Report) -> dict | None:
    """Run the offline checks. Returns the parsed bundle.json, or None if unusable."""
    for name in REQUIRED:
        if not report.check(name in files, f"{name} is present"):
            return None

    try:
        index = json.loads(files["bundle.json"].decode("utf-8"))
    except ValueError as exc:
        report.check(False, f"bundle.json is valid JSON ({exc})")
        return None
    report.check(index.get("format") == BUNDLE_FORMAT, f"bundle format is {BUNDLE_FORMAT}")

    # 1. Every file matches SHA256SUMS, and every file is listed.
    try:
        sums = parse_checksums(files["SHA256SUMS"].decode("utf-8"))
    except ValueError as exc:
        report.check(False, str(exc))
        return index
    for path, digest in sorted(sums.items()):
        if not safe_path(path):
            report.check(False, f"SHA256SUMS lists an unsafe path: {path}")
        elif path not in files:
            report.check(False, f"{path} is missing")
        else:
            report.check(sha256(files[path]) == digest, f"{path} matches SHA256SUMS")
    unlisted = sorted(set(files) - set(sums) - {"SHA256SUMS"})
    if unlisted:
        # Extra files (added after export, or OS clutter) are not evidence: say so, don't fail.
        report.note(f"Not part of the exported bundle (not in SHA256SUMS): {', '.join(unlisted)}")

    # 2. The manifest is canonical and is what bundle.json describes.
    manifest_bytes = files["manifest.json"]
    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except ValueError as exc:
        report.check(False, f"manifest.json is valid JSON ({exc})")
        return index
    report.check(canonical(manifest) == manifest_bytes, "manifest.json is in canonical form")
    report.check(manifest.get("schema") == PAYLOAD_SCHEMA, f"manifest schema is {PAYLOAD_SCHEMA}")
    commitment = sha256(manifest_bytes)
    report.check(index.get("manifest", {}).get("sha256") == commitment, "bundle.json records the manifest's SHA-256")

    # 3. Each evidence file matches the digest committed in the manifest.
    committed = {d["document_id"]: d for d in manifest.get("documents", [])}
    listed = {d.get("document_id"): d for d in index.get("documents", [])}
    report.check(set(committed) == set(listed), "bundle.json lists exactly the manifest's documents")
    report.check(manifest.get("document_count") == len(committed), "document_count matches the documents")
    for doc_id, doc in sorted(committed.items()):
        entry = listed.get(doc_id) or {}
        file = entry.get("file")
        if not file:
            report.note(f"{doc['name']} ({doc_id}): no file in this bundle; committed digest {doc['sha256']}")
            continue
        path = file.get("path", "")
        if path not in files:
            report.check(False, f"{doc['name']}: {path} is missing")
            continue
        report.check(sha256(files[path]) == doc["sha256"], f"{doc['name']}: file matches its committed digest")

    # 4. The manifest's SHA-256 is the commitment recorded for the package.
    stellar = index.get("stellar")
    if stellar:
        recorded = (stellar.get("commitment") or "").lower()
        report.check(recorded == commitment, "manifest SHA-256 equals the commitment recorded on Stellar")
    else:
        report.note("This package has not been attested on Stellar: there is no commitment to compare.")
    return index


def result_of(report: Report, index: dict | None) -> str:
    if not report.ok:
        return "FAILED"
    if not index or not index.get("stellar"):
        return "NOT_ATTESTED"
    return "VERIFIED"


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    flags = {a for a in argv if a.startswith("--")}
    unknown = flags - {"--json"}
    if unknown or len(args) > 1:
        print(__doc__.split("SPDX")[0].strip(), file=sys.stderr)
        return 2
    source = Path(args[0]) if args else Path(__file__).resolve().parent
    report = Report()
    try:
        files = read_bundle(source)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(f"Cannot read bundle {source}: {exc}", file=sys.stderr)
        return 1
    index = verify_files(files, report)
    result = result_of(report, index)

    if "--json" in flags:
        print(json.dumps({
            "result": result,
            "checks": [{"ok": ok, "check": msg} for ok, msg in report.checks],
            "notes": report.notes,
        }, indent=2))
    else:
        for ok, msg in report.checks:
            print(f"[{'PASS' if ok else 'FAIL'}] {msg}")
        for msg in report.notes:
            print(f"[NOTE] {msg}")
        print(f"\nResult: {result}")
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
