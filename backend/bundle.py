"""Portable evidence bundles: everything needed to check a package away from TALA.

A bundle holds the package's evidence files, its canonical manifest (the exact
bytes whose SHA-256 is the commitment, see spec/canonicalization/v1.md), the
SHA-256 of every document, and the Stellar transaction that recorded the
commitment. The layout is specified in spec/bundle/v1.md.

This module has no database or network access: the server gathers the records
and file contents and passes them in, which keeps the format easy to test.
"""
import re

import evidence as ev

BUNDLE_FORMAT = "tala.evidence-bundle.v1"
BUNDLE_FORMAT_VERSION = "1.0.0"

MANIFEST_PATH = "manifest.json"
INDEX_PATH = "bundle.json"
CHECKSUMS_PATH = "SHA256SUMS"
DOCUMENTS_DIR = "documents"

STELLAR_NETWORK_PASSPHRASE = "Test SDF Network ; September 2015"

# How a document's file is represented in a bundle.
FILE_INCLUDED = "included"          # the file is in documents/ and matches its digest
FILE_NOT_STORED = "not_stored"      # TALA holds only the digest (e.g. demo records)
FILE_UNAVAILABLE = "unavailable"    # a file is stored but could not be read for export
FILE_DIGEST_MISMATCH = "digest_mismatch"  # included, but it no longer matches the committed digest

_SAFE_EXT = re.compile(r"^[a-z0-9]{1,10}$")
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def safe_component(text: str, fallback: str = "package") -> str:
    """A string that is safe as one path component in a ZIP on any OS."""
    cleaned = _SAFE_NAME.sub("-", text or "").strip(".-")
    return cleaned[:80] or fallback


def document_path(doc: dict) -> str:
    """Where a document's file goes in the bundle: documents/<document_id>[.<ext>].

    The identifier, not the uploaded name, is used so paths are unique and
    safe; the original file name is kept in bundle.json.
    """
    name = doc.get("original_filename") or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    suffix = f".{ext}" if _SAFE_EXT.match(ext) else ""
    return f"{DOCUMENTS_DIR}/{safe_component(doc['id'], 'document')}{suffix}"


def bundle_root(package: dict) -> str:
    """The single top-level folder inside the ZIP."""
    return f"tala-bundle-{safe_component(package.get('package_code') or package['id'])}"


def stellar_reference(package: dict) -> dict | None:
    """The Stellar record of the package's commitment, or None if it was never attested."""
    if not package.get("stellar_tx"):
        return None
    method = package.get("stellar_method") or "memo"
    ref = {
        "network": "testnet",
        "network_passphrase": STELLAR_NETWORK_PASSPHRASE,
        "method": method,
        "tx_hash": package["stellar_tx"],
        "ledger": package.get("stellar_ledger"),
        "commitment": package.get("stellar_commitment"),
        "attested_at": package.get("attested_at"),
        "explorer_url": package.get("explorer_url"),
        "horizon_url": package.get("horizon_url"),
    }
    if method == "soroban":
        ref["contract_id"] = package.get("contract_id")
        ref["contract_url"] = package.get("contract_url")
    else:
        ref["memo_type"] = "hash"
    return ref


def build_index(package: dict, project: dict, milestone: dict | None, documents: list[dict],
                files: dict[str, bytes | None], exported_by: dict, exported_at: str) -> tuple[dict, bytes]:
    """Return (bundle.json contents, manifest bytes) for a package.

    `files` maps a document id to its file contents; a missing key means TALA
    stores no file for it, and None means a stored file could not be read.
    """
    payload = ev.build_package_payload(project, milestone, documents)
    manifest = ev.canonical_bytes(payload)
    recomputed = ev.commitment_of(manifest)
    stellar = stellar_reference(package)
    recorded = stellar["commitment"] if stellar else None

    entries = []
    for committed in payload["documents"]:
        doc = next(d for d in documents if d["id"] == committed["document_id"])
        entry = {
            "document_id": committed["document_id"],
            "name": committed["name"],
            "document_type": committed["document_type"],
            "sha256": committed["sha256"],
            "file_status": FILE_NOT_STORED,
            "file": None,
        }
        if doc["id"] in files:
            data = files[doc["id"]]
            if data is None:
                entry["file_status"] = FILE_UNAVAILABLE
            else:
                digest = ev.commitment_of(data)
                entry["file_status"] = FILE_INCLUDED if digest == committed["sha256"] else FILE_DIGEST_MISMATCH
                entry["file"] = {
                    "path": document_path(doc),
                    "sha256": digest,
                    "size": len(data),
                    "content_type": doc.get("content_type"),
                    "original_filename": doc.get("original_filename"),
                }
        entries.append(entry)

    index = {
        "format": BUNDLE_FORMAT,
        "format_version": BUNDLE_FORMAT_VERSION,
        "canonicalization": {
            "spec": "https://github.com/chelledev-ops/tala/blob/main/spec/canonicalization/v1.md",
            "version": ev.CANONICALIZATION_SPEC_VERSION,
            "schema": ev.PAYLOAD_SCHEMA,
        },
        "package": {
            "package_id": package["id"],
            "package_code": package.get("package_code"),
            "project_id": package["project_id"],
            "milestone_id": package.get("milestone_id"),
            "scope": "milestone" if milestone else "project",
            "status": package.get("status"),
            "created_at": package.get("created_at"),
        },
        "manifest": {"path": MANIFEST_PATH, "sha256": recomputed, "size": len(manifest)},
        "commitment": {
            "recomputed": recomputed,
            "recorded": recorded,
            "matches": None if recorded is None else recomputed == recorded,
        },
        "stellar": stellar,
        "documents": entries,
        "export": {
            "exported_at": exported_at,
            "exported_by": {"email": exported_by.get("email"), "role": exported_by.get("role")},
            "exporter": "TALA",
        },
    }
    return index, manifest
