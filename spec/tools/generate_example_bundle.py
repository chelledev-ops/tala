"""Generate (or check) the example bundle in spec/bundle/example/.

The example is built by TALA's own exporter (backend/bundle.py) from synthetic
records, then extracted, so implementers can read every file directly.

    python spec/tools/generate_example_bundle.py           # rewrite spec/bundle/example/
    python spec/tools/generate_example_bundle.py --check   # fail if it is out of date

SPDX-License-Identifier: MIT
"""
import hashlib
import io
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "spec" / "bundle" / "example"
sys.path.insert(0, str(ROOT / "backend"))

import bundle  # noqa: E402
import evidence as ev  # noqa: E402

FILE_A = b"Appropriation Ordinance No. 2026-014 (synthetic example)\n"
FILE_B = b"Notice of Award, Barangay Road Rehabilitation (synthetic example)\n"

PROJECT = {
    "id": "example-project", "project_code": "PRJ-EX-2026-001",
    "name": "Example Barangay Road Rehabilitation", "lgu_name": "Municipality of Example",
}
MILESTONE = {
    "id": "example-milestone", "event": "Contract Awarded", "title": "Contract Awarded",
    "date": "2026-02-01", "responsible_office": "Bids and Awards Committee", "amount": 48500000,
    "status": "Completed", "verification_status": "Approved",
}
DOCUMENTS = [
    {"id": "example-doc-1", "name": "Appropriation Ordinance No. 2026-014",
     "document_type": "Appropriation Ordinance", "sha256": hashlib.sha256(FILE_A).hexdigest(),
     "uploaded_date": "2026-01-15", "status": "Approved", "storage_path": "x",
     "original_filename": "ordinance.txt", "content_type": "text/plain"},
    {"id": "example-doc-2", "name": "Notice of Award", "document_type": "Notice of Award",
     "sha256": hashlib.sha256(FILE_B).hexdigest(), "uploaded_date": "2026-02-01",
     "status": "Approved", "storage_path": "y", "original_filename": "notice-of-award.txt",
     "content_type": "text/plain"},
    {"id": "example-doc-3", "name": "Site inspection report", "document_type": "Inspection Report",
     "sha256": "5d41402abc4b2a76b9719d911017c592" * 2, "uploaded_date": "2026-02-10",
     "status": "Submitted"},
]
FILES = {"example-doc-1": FILE_A, "example-doc-2": FILE_B}

# An illustrative Stellar reference: well formed, but not a real transaction.
TX = "0e" * 32
PACKAGE = {
    "id": "example-package", "package_code": "PKG-EXAMPLE-001", "project_id": "example-project",
    "milestone_id": "example-milestone", "status": "Attested", "created_at": "2026-02-11T08:00:00+00:00",
    "stellar_commitment": ev.compute_package_hash(PROJECT, MILESTONE, DOCUMENTS)[1],
    "stellar_method": "soroban", "stellar_tx": TX, "stellar_ledger": 1000000,
    "attested_at": "2026-02-11T08:05:00+00:00",
    "explorer_url": f"https://stellar.expert/explorer/testnet/tx/{TX}",
    "horizon_url": f"https://horizon-testnet.stellar.org/transactions/{TX}",
    "contract_id": "CAAQCAIBAEAQCAIBAEAQCAIBAEAQCAIBAEAQCAIBAEAQCAIBAEAQC526",
    "contract_url": "https://stellar.expert/explorer/testnet/contract/"
                    "CAAQCAIBAEAQCAIBAEAQCAIBAEAQCAIBAEAQCAIBAEAQCAIBAEAQC526",
}
EXPORTED_BY = {"email": "auditor@example.gov.ph", "role": "Auditor"}
EXPORTED_AT = "2026-12-04T00:00:00+00:00"


def files() -> dict[str, bytes]:
    """{path relative to spec/bundle/example: bytes} for the example bundle."""
    data, _ = bundle.build_bundle(PACKAGE, PROJECT, MILESTONE, DOCUMENTS, FILES, EXPORTED_BY, EXPORTED_AT)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        return {i.filename: zf.read(i) for i in zf.infolist()}


def main(argv: list[str]) -> int:
    expected = files()
    if "--check" in argv:
        actual = {p.relative_to(OUT).as_posix(): p.read_bytes()
                  for p in OUT.rglob("*") if p.is_file() and p.name != "README.md"}
        if actual != expected:
            for path in sorted(set(actual) | set(expected)):
                if actual.get(path) != expected.get(path):
                    print(f"out of date: {path}")
            return 1
        return 0
    for path, data in expected.items():
        target = OUT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(f"wrote {len(expected)} files to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
