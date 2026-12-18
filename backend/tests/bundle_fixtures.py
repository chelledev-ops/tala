"""Records for the evidence bundle tests: one attested package with two stored files and one digest-only document."""
import hashlib

FILE_A = b"%PDF-1.4\nAppropriation Ordinance No. 2026-014\n"
FILE_B = b"\x89PNG\r\n\x1a\nsite photo"

PROJECT = {
    "id": "p1", "project_code": "PRJ-SI-2026-001",
    "name": "San Isidro Barangay Road Rehabilitation Program",
    "lgu_name": "Municipality of San Isidro",
}
MILESTONE = {
    "id": "m1", "event": "Budget Approved", "title": "Budget Approved", "date": "2026-01-15",
    "responsible_office": "Sangguniang Bayan", "amount": 50000000, "status": "Completed",
    "verification_status": "Approved",
}
DOCUMENTS = [
    {"id": "d1", "name": "Appropriation Ordinance", "document_type": "Appropriation Ordinance",
     "sha256": hashlib.sha256(FILE_A).hexdigest(), "uploaded_date": "2026-01-15", "status": "Approved",
     "storage_path": "tala/evidence/p1/a.pdf", "original_filename": "ordinance.PDF",
     "content_type": "application/pdf"},
    {"id": "d2", "name": "Site photo", "document_type": "Photo",
     "sha256": hashlib.sha256(FILE_B).hexdigest(), "uploaded_date": "2026-01-16", "status": "Approved",
     "storage_path": "tala/evidence/p1/b.png", "original_filename": "../../etc/photo.png",
     "content_type": "image/png"},
    {"id": "d3", "name": "Demo notice", "document_type": "Notice of Award",
     "sha256": "c" * 64, "uploaded_date": "2026-01-17", "status": "Submitted"},
]
FILES = {"d1": FILE_A, "d2": FILE_B}
USER = {"email": "auditor@example.gov.ph", "role": "Auditor"}
EXPORTED_AT = "2026-12-04T00:00:00+00:00"


def package(commitment: str | None, method: str = "soroban") -> dict:
    pkg = {
        "id": "pkg-1", "package_code": "PKG-2026-001", "project_id": "p1", "milestone_id": "m1",
        "document_ids": ["d1", "d2", "d3"], "status": "Draft", "created_at": "2026-01-20T00:00:00+00:00",
    }
    if commitment:
        pkg.update({
            "status": "Attested", "stellar_commitment": commitment, "stellar_method": method,
            "stellar_tx": "ab" * 32, "stellar_ledger": 123456, "attested_at": "2026-01-21T00:00:00+00:00",
            "explorer_url": "https://stellar.expert/explorer/testnet/tx/" + "ab" * 32,
            "horizon_url": "https://horizon-testnet.stellar.org/transactions/" + "ab" * 32,
        })
        if method == "two_party":
            pkg.update({"two_party_account": "G" + "A" * 55,
                        "two_party_signers": {"tala": "G" + "B" * 55, "reviewer": "G" + "C" * 55}})
        if method == "soroban":
            pkg.update({"contract_id": "C" + "A" * 55,
                        "contract_url": "https://stellar.expert/explorer/testnet/contract/C" + "A" * 55})
    return pkg
