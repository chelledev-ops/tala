# Verification study: rebuilding attested packages

This study checks that people other than the one who finalized an evidence
package can rebuild it from its records, recompute its SHA-256 commitment
exactly as TALA does, and confirm that commitment against the transaction that
attested it on Stellar Testnet. It also checks that a controlled change to the
package is caught.

| File | What it is |
|---|---|
| [`study.json`](study.json) | The packages in the study, their attestation transactions, and who finalized them (by pseudonym) |
| [`PARTICIPANT.md`](PARTICIPANT.md) | Step-by-step instructions for one participant |
| [`snapshots/`](snapshots) | The public records of every study package, saved 2026-12-08 |
| [`attempts/`](attempts) | One JSON record per participant attempt; these are the study's results |
| [`pilot/`](pilot) | Pilot runs by the tooling author. They check the procedure and are **not** counted |
| [`REPORT.md`](REPORT.md) | The report generated from `attempts/` and `pilot/` |
| [`FINDINGS.md`](FINDINGS.md) | Exceptions, reproducibility observations and the fixes they led to |

## What is being checked

1. **Reconstruction.** The package is rebuilt from its project, milestone and
   document records using the documented packaging process
   ([canonicalization v1](../spec/canonicalization/v1.md), sections 3–4).
   The SHA-256 is computed twice: once by `backend/evidence.py`, the code TALA
   attests with, and once by the
   [reference implementation](../spec/reference/tala_canonical.py). The two
   must agree.
2. **On-chain lookup.** The attestation transaction is fetched from Horizon
   Testnet with the Stellar Python SDK (`stellar_sdk.Server`). The commitment
   is read from the signed envelope (`TransactionEnvelope`): the hash memo for
   memo attestations, or the `commitment` argument of the contract's
   `attest` call for Soroban attestations. The envelope's hash must equal the
   transaction hash asked for, and Horizon must report the Testnet passphrase.
3. **Comparison.** The reconstructed hash is compared with the on-chain one.

| Outcome | Meaning |
|---|---|
| `MATCH` | The rebuilt package gives exactly the committed hash |
| `MISMATCH` | Both hashes are known and they differ, or the transaction failed |
| `NOT_RECONSTRUCTABLE` | Records the package was built from no longer exist |
| `NOT_ATTESTED` | The package has no attestation transaction |
| `LOOKUP_FAILED` | The transaction could not be fetched or decoded |

## Independence

An attempt counts only if the participant did **not** finalize the package.
Every live package was created and attested by the LGU Administrator account
(pseudonym `F01` in `study.json`), the only role that can attest. Anyone who
holds or held that account cannot take part. `study.py attempt` refuses an
attempt by a listed finalizer, and one where the participant has not confirmed
with `--confirm-not-finalizer` that they did not finalize it.

Participants are identified by a roster pseudonym (`P01`, `P02`, …), never by
name or e-mail. The roster that maps pseudonyms to people is kept by the study
coordinator, outside this repository.

Pilot runs use the role `pilot` and are reported separately. They are never
counted towards the requirement.

## Requirements

- At least **10** attempts by participants who did not finalize the package.
- At least one **unchanged** package gives a `MATCH`.
- At least one **controlled modification** gives a `MISMATCH`.
- Every outcome, exception, transaction reference and environment is recorded.

`REPORT.md` shows each requirement as met or not met, computed from the
records in `attempts/`.

## Controlled modifications

Applied to the participant's local copy of a snapshot, never to TALA:

| Key | Change | Expected |
|---|---|---|
| `document_digest` | One hex digit of the first document's SHA-256, as if its file were replaced | `MISMATCH` |
| `document_name` | Append " (revised)" to the first document's name | `MISMATCH` |
| `document_status` | Change the first document's review status | `MISMATCH` |
| `document_date` | Change the first document's upload date | `MISMATCH` |
| `project_name` | Add a trailing space to the project name | `MISMATCH` |
| `drop_document` | Remove the last document from the package | `MISMATCH` |
| `reorder_records` | Reverse the order records are listed in (a control: order is not committed) | `MATCH` |

## Regenerating the report

```sh
cd backend
python study.py report --out ../verification/REPORT.md
```

The report only reads the records. To add results, add attempt records; do
not edit existing ones. `study.py report` lists any record it cannot use under
"Rejected records".
