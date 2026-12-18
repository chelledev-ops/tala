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
BUNDLE_FORMAT_VERSION = "1.2.0"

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
    elif method == "two_party":
        # spec/attestation/two-party-v1.md §3: the keys are labels a verifier checks on the ledger.
        ref["account"] = package.get("two_party_account")
        ref["signers"] = dict(package.get("two_party_signers") or {})
        ref["memo_type"] = "hash"
        proof = package.get("two_party_proof")
        if proof:
            # The signed envelope and the signer history, so the signatures can be
            # checked even after a Testnet reset (two-party-v1 §6).
            ref["proof"] = {k: proof.get(k) for k in ("envelope_xdr", "signer_history", "captured_at", "horizon")}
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


# ---------- Writing the ZIP ----------

# Fixed entry timestamps keep bundles byte-for-byte reproducible from the same records.
_ZIP_DATE = (1980, 1, 1, 0, 0, 0)


def checksums(entries: dict[str, bytes]) -> bytes:
    """A SHA256SUMS file in the format `sha256sum -c` reads: "<hex>  <path>" per line."""
    lines = [f"{ev.commitment_of(data)}  {path}\n" for path, data in sorted(entries.items())]
    return "".join(lines).encode("utf-8")


def write_zip(root: str, entries: dict[str, bytes]) -> bytes:
    """Write the entries under one root folder, sorted, with fixed timestamps."""
    import io
    import zipfile

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(entries):
            info = zipfile.ZipInfo(f"{root}/{path}", date_time=_ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, entries[path])
    return out.getvalue()


VERIFIER_PATH = "verify.py"
README_PATH = "README.txt"


def verifier_source() -> bytes:
    """The standalone verifier shipped in every bundle (bundle_verify.py), with LF line endings."""
    from pathlib import Path

    return (Path(__file__).with_name("bundle_verify.py").read_bytes()).replace(b"\r\n", b"\n")


def readme(index: dict) -> bytes:
    """Plain-text instructions for whoever receives the bundle."""
    pkg = index["package"]
    stellar = index["stellar"]
    lines = [
        f"TALA evidence bundle: {pkg['package_code']}",
        "",
        "This folder holds an evidence package exported from TALA, with everything",
        "needed to check it without TALA's servers:",
        "",
        "  manifest.json  the canonical manifest; its SHA-256 is the package's commitment",
        "  bundle.json    package details, document digests and the Stellar reference",
        "  documents/     the evidence files that were available for export",
        "  SHA256SUMS     the SHA-256 of every file above",
        "  verify.py      a verifier that needs only Python 3.9 or later",
        "",
        "To check it:",
        "",
        "  python verify.py            offline checks",
        "  python verify.py --online   also confirm the commitment on Stellar Testnet",
        "",
        "or, without Python: sha256sum -c SHA256SUMS, then compare the SHA-256 of",
        "manifest.json with the commitment recorded on Stellar.",
        "",
        f"Commitment (SHA-256 of manifest.json): {index['manifest']['sha256']}",
    ]
    if stellar:
        lines += [
            f"Stellar Testnet transaction: {stellar['tx_hash']}",
            f"  {stellar.get('explorer_url') or ''}".rstrip(),
        ]
        if stellar.get("contract_id"):
            lines.append(f"Attestation contract: {stellar['contract_id']}")
    else:
        lines.append("This package had not been attested on Stellar when it was exported.")
    lines += [
        "",
        "A match shows the package is unchanged since it was attested. It does not show",
        "that the information in it is true, complete or legally sufficient.",
        "",
        "The documents may contain sensitive information. Share this bundle only with",
        "people who are authorized to see them.",
        "",
        "Format: spec/bundle/v1.md and spec/canonicalization/v1.md at",
        "https://github.com/chelledev-ops/tala (MIT License).",
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def build_bundle(package: dict, project: dict, milestone: dict | None, documents: list[dict],
                 files: dict[str, bytes | None], exported_by: dict, exported_at: str) -> tuple[bytes, dict]:
    """Return (ZIP bytes, bundle.json contents) for a package."""
    import json

    index, manifest = build_index(package, project, milestone, documents, files, exported_by, exported_at)
    entries = {
        MANIFEST_PATH: manifest,
        INDEX_PATH: (json.dumps(index, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        VERIFIER_PATH: verifier_source(),
        README_PATH: readme(index),
    }
    for doc in index["documents"]:
        if doc["file"]:
            entries[doc["file"]["path"]] = files[doc["document_id"]]
    entries[CHECKSUMS_PATH] = checksums(entries)
    return write_zip(bundle_root(package), entries), index
