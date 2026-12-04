"""Generate (or check) the canonicalization v1 test vectors.

Expected values come from TALA's production implementation, backend/evidence.py,
so the vectors record what TALA actually commits to. The reference
implementation is tested against them separately.

    python spec/tools/generate_vectors.py           # write spec/canonicalization/vectors/v1/*.json
    python spec/tools/generate_vectors.py --check   # fail if any file is missing or out of date

SPDX-License-Identifier: MIT
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "spec" / "canonicalization" / "vectors" / "v1"
sys.path.insert(0, str(ROOT / "backend"))

import evidence as ev  # noqa: E402

PROJECT = {
    "id": "p1",
    "project_code": "PRJ-SI-2026-001",
    "name": "San Isidro Barangay Road Rehabilitation Program",
    "lgu_name": "Municipality of San Isidro",
}

MILESTONE = {
    "id": "m1",
    "event": "Budget Approved",
    "title": "Budget Approved",
    "date": "2026-01-15",
    "responsible_office": "Sangguniang Bayan",
    "amount": 50000000,
    "status": "Completed",
    "verification_status": "Approved",
}

DOC_A = {
    "id": "d1", "name": "Appropriation Ordinance No. 2026-014",
    "document_type": "Appropriation Ordinance", "sha256": "a" * 64,
    "uploaded_date": "2026-01-15", "status": "Approved",
}
DOC_B = {
    "id": "d2", "name": "Notice of Award",
    "document_type": "Notice of Award", "sha256": "b" * 64,
    "uploaded_date": "2026-02-01", "status": "Approved",
}


def case(name, description, project, milestone, documents):
    return {"name": name, "description": description,
            "input": {"project": project, "milestone": milestone, "documents": documents}}


CASES = [
    case("01-project-scope",
         "A package for a whole project: milestone is null.",
         PROJECT, None, [DOC_A, DOC_B]),
    case("02-milestone-scope",
         "A package scoped to one milestone.",
         PROJECT, MILESTONE, [DOC_A, DOC_B]),
    case("03-single-document",
         "A milestone package with one document; document_count is 1.",
         PROJECT, MILESTONE, [DOC_A]),
    case("04-null-amount-and-approval",
         "A milestone with no amount and no verification status: both become null.",
         PROJECT, {k: v for k, v in MILESTONE.items() if k not in ("amount", "verification_status")},
         [DOC_A]),
    case("05-extra-fields-ignored",
         "Stored records carry fields that are not committed (section 3.6); "
         "the commitment equals 02-milestone-scope.",
         {**PROJECT, "value": 50000000, "contractor": "Example Builders Corp.", "status": "In Progress"},
         {**MILESTONE, "order": 1, "category": "Budget"},
         [{**DOC_A, "storage_path": "tala/evidence/p1/x.pdf", "original_filename": "ordinance.pdf",
           "content_type": "application/pdf", "size": 48213},
          {**DOC_B, "is_demo": True, "stellar_status": "Attested"}]),
    case("06-non-ascii",
         "Non-ASCII text is written as UTF-8, not escaped: Filipino place names, "
         "an en dash, a peso sign, U+2028 and a character outside the BMP.",
         {**PROJECT, "name": "Parañaque–Las Piñas Drainage ₱ Upgrade",
          "lgu_name": "Lungsod ng Parañaque"},
         {**MILESTONE, "responsible_office": "Tanggapan ng Punong Bayan (Mayor's Office)"},
         [{**DOC_A, "name": "Kontrata \U0001F4C4 sa Pagpapagawa"}]),
    case("07-escapes",
         "Quotes, backslashes and control characters are escaped; '/' and U+007F are not.",
         {**PROJECT, "name": 'Road "C-5" Extension \\ Phase 2/3'},
         {**MILESTONE, "title": "Line one\nLine two\tTabbed\r\b\f"},
         [{**DOC_A, "name": "Escape \x1b and NUL \x00 and DEL \x7f"}]),
    case("08-unicode-not-normalized",
         "The same visible name in decomposed form (n + U+0303) is a different string "
         "from 06's precomposed form, so it gives a different commitment.",
         {**PROJECT, "name": "Parañaque Drainage", "lgu_name": "Lungsod ng Parañaque"},
         None, [DOC_A]),
    case("09-large-integer-amount",
         "A large integer amount is written in full, with no exponent or fraction.",
         PROJECT, {**MILESTONE, "amount": 1250000000000}, [DOC_A]),
    case("10-float-amounts",
         "Non-integer amounts use the shortest round-trip form; an integral float keeps "
         "'.0', so this differs from 02-milestone-scope (section 2.5).",
         PROJECT, {**MILESTONE, "amount": 50000000.0}, [DOC_A, DOC_B]),
    case("11-fractional-amount",
         "A fractional amount (centavos).",
         PROJECT, {**MILESTONE, "amount": 1234567.89}, [DOC_A]),
    case("12-input-order-ignored",
         "The same documents as 02-milestone-scope in reverse order: documents are sorted "
         "by document_id, so the commitment equals 02.",
         PROJECT, MILESTONE, [DOC_B, DOC_A]),
    case("13-document-id-string-order",
         "document_id is sorted as a string by code point, not as a number: "
         "'doc-10' sorts before 'doc-2', and uppercase before lowercase.",
         PROJECT, None,
         [{**DOC_A, "id": i, "sha256": f"{n:064x}"}
          for n, i in enumerate(["doc-2", "doc-10", "doc-1", "Doc-3", "doc-02"], start=1)]),
    case("14-uuid-identifiers",
         "Identifiers as TALA stores them in production (UUIDv4 strings) and real SHA-256 digests.",
         {**PROJECT, "id": "0f6b6f2e-3c1d-4b8e-9a51-6f0d2b7c9e14"},
         {**MILESTONE, "id": "5a2f7c1e-8b3d-4e6f-a2c9-1d7e3b5f9a08"},
         [{**DOC_A, "id": "c3e1b2a4-7d6f-4a8b-9c0e-2f1d3b5a7c9e",
           "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
          {**DOC_B, "id": "7b9d1f3a-5c2e-4d8b-8a6f-0e4c2a9b1d7f",
           "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"}]),
    case("15-tampered-name",
         "02-milestone-scope with one document renamed: the commitment changes.",
         PROJECT, MILESTONE, [{**DOC_A, "name": "[TAMPERED] " + DOC_A["name"]}, DOC_B]),
    case("16-tampered-file-digest",
         "02-milestone-scope with a different file behind one document: the commitment changes.",
         PROJECT, MILESTONE, [{**DOC_A, "sha256": "c" * 64}, DOC_B]),
]


def build(c: dict) -> dict:
    inp = c["input"]
    payload = ev.build_package_payload(inp["project"], inp["milestone"], inp["documents"])
    canonical, sha = ev.compute_package_hash(inp["project"], inp["milestone"], inp["documents"])
    return {
        "name": c["name"],
        "description": c["description"],
        "spec_version": ev.CANONICALIZATION_SPEC_VERSION,
        "input": inp,
        "payload": payload,
        "canonical": canonical,
        "canonical_sha256": sha,
    }


def render(vector: dict) -> str:
    return json.dumps(vector, indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    check = "--check" in argv
    stale = []
    for c in CASES:
        path = OUT / f"{c['name']}.json"
        text = render(build(c))
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(path.name)
        else:
            OUT.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
    known = {f"{c['name']}.json" for c in CASES}
    extra = sorted(p.name for p in OUT.glob("*.json") if p.name not in known)
    if check:
        for name in stale:
            print(f"out of date: {name}")
        for name in extra:
            print(f"no case generates: {name}")
        return 1 if stale or extra else 0
    print(f"wrote {len(CASES)} vectors to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
