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
