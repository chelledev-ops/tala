"""Reference implementation of TALA evidence package canonicalization v1.

Implements spec/canonicalization/v1.md with the Python standard library only.
The encoder is written out rule by rule rather than calling json.dumps, so it
documents the rules as code and checks the specification independently of the
implementation TALA runs in production (backend/evidence.py).

Usage:
    python tala_canonical.py input.json        # {"project": ..., "milestone": ..., "documents": [...]}
    python tala_canonical.py --vector v.json   # check one test vector

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import hashlib
import json
import math
import sys

SPEC_VERSION = "1.0.0"
SCHEMA = "isla-proof.evidence-package.v1"
NETWORK = "stellar-testnet"

_SHORT_ESCAPES = {
    '"': r'\"',
    "\\": r"\\",
    "\b": r"\b",
    "\t": r"\t",
    "\n": r"\n",
    "\f": r"\f",
    "\r": r"\r",
}


def encode_string(s: str) -> str:
    """Section 2.4."""
    out = ['"']
    for ch in s:
        if ch in _SHORT_ESCAPES:
            out.append(_SHORT_ESCAPES[ch])
        elif ord(ch) < 0x20:
            out.append(r"\u%04x" % ord(ch))
        elif 0xD800 <= ord(ch) <= 0xDFFF:
            raise ValueError("unpaired surrogate in string")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def encode_number(n) -> str:
    """Section 2.5."""
    if isinstance(n, int):
        return str(n)
    if math.isnan(n) or math.isinf(n):
        raise ValueError("NaN and infinities are not allowed")
    return repr(n)


def encode(value) -> str:
    """Sections 2.1 to 2.6."""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, (int, float)):
        return encode_number(value)
    if isinstance(value, str):
        return encode_string(value)
    if isinstance(value, list):
        return "[" + ",".join(encode(v) for v in value) + "]"
    if isinstance(value, dict):
        keys = sorted(value)  # Python compares str by code point (section 2.2)
        return "{" + ",".join(encode_string(k) + ":" + encode(value[k]) for k in keys) + "}"
    raise TypeError(f"cannot encode {type(value).__name__}")


def build_payload(project: dict, milestone: dict | None, documents: list[dict]) -> dict:
    """Section 3."""
    docs = [
        {
            "document_id": d["id"],
            "name": d["name"],
            "document_type": d["document_type"],
            "sha256": d["sha256"],
            "uploaded_date": d["uploaded_date"],
            "status": d["status"],
        }
        for d in documents
    ]
    docs.sort(key=lambda d: d["document_id"])
    return {
        "schema": SCHEMA,
        "network": NETWORK,
        "project": {
            "project_id": project["id"],
            "project_code": project["project_code"],
            "name": project["name"],
            "lgu": project["lgu_name"],
        },
        "milestone": None if milestone is None else {
            "milestone_id": milestone["id"],
            "event": milestone["event"],
            "title": milestone["title"],
            "date": milestone["date"],
            "responsible_office": milestone["responsible_office"],
            "amount": milestone.get("amount"),
            "status": milestone["status"],
            "approval_status": milestone.get("verification_status"),
        },
        "documents": docs,
        "document_count": len(docs),
    }


def canonical_bytes(payload: dict) -> bytes:
    """Section 2.7."""
    return encode(payload).encode("utf-8")


def commitment(payload: dict) -> str:
    """Section 4."""
    return hashlib.sha256(canonical_bytes(payload)).hexdigest()


def check_vector(vector: dict) -> list[str]:
    """Return the ways this implementation disagrees with a test vector (empty if none)."""
    inp = vector["input"]
    payload = build_payload(inp["project"], inp.get("milestone"), inp["documents"])
    problems = []
    if payload != vector["payload"]:
        problems.append("payload differs")
    if encode(payload) != vector["canonical"]:
        problems.append("canonical JSON differs")
    if commitment(payload) != vector["canonical_sha256"]:
        problems.append("commitment differs")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "--vector":
        with open(argv[2], encoding="utf-8") as f:
            vector = json.load(f)
        problems = check_vector(vector)
        print(f"{vector['name']}: " + ("ok" if not problems else "; ".join(problems)))
        return 1 if problems else 0
    if len(argv) == 2:
        with open(argv[1], encoding="utf-8") as f:
            inp = json.load(f)
        payload = build_payload(inp["project"], inp.get("milestone"), inp["documents"])
        sys.stdout.buffer.write(canonical_bytes(payload) + b"\n")
        print(commitment(payload))
        return 0
    print(__doc__.split("SPDX")[0].strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
