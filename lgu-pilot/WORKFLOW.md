# Pilot workflow

The pilot follows one path from a project record to a public verification.
Each stage names who does it, what TALA does, what is recorded, and where the
current system falls short of what a pilot needs. Roles are defined in
[ROLES.md](ROLES.md).

```text
 1 Project record ─► 2 Milestones ─► 3 Evidence submission ─► 4 Review
                                                                  │
 8 Public verification ◄─ 7 Attestation ◄─ 6 SHA-256 ◄─ 5 Evidence package
```

## 1. Project record

**Who:** project encoder. **Checked by:** reviewer.

The encoder enters the project as the LGU already publishes it: name, project
code, location, implementing office, contractor, funding source, contract
amount, start and target dates, status. Every field the encoder enters may be
part of a package commitment (see
[canonicalization v1](../spec/canonicalization/v1.md)), so the record must
match the LGU's public source exactly, including spelling.

**Recorded:** the project record, and an audit entry (`PROJECT_CREATED`,
`PROJECT_UPDATED`) with every changed field's old and new value.

The encoder uses the **Records** screen (`POST /api/projects`,
`PATCH /api/projects/{id}`). Once a package covering the project is attested,
the fields that package commits to (project code, name and LGU) are locked:
changing them would make the package verify as a mismatch, so corrections go
through a new package (stage 5). Other fields stay editable.

**Gap:** the encoder signs in as an administrator; there is no separate
encoder account.

## 2. Milestones

**Who:** project encoder. **Checked by:** reviewer.

The encoder adds the milestones the LGU already reports for the project (for
example mobilization, 50% accomplishment, completion and turnover), with their
order, target dates and status. A milestone scopes a package: a
milestone-level package commits the milestone record together with the
project record.

**Recorded:** the milestone record.

The encoder adds and edits milestones on the same **Records** screen. A
milestone's committed fields (event, title, date, office, amount, status and
verification status) lock once a package scoped to it is attested.

## 3. Evidence submission

**Who:** evidence submitter.

The submitter uploads each supporting document against its milestone, from the
project page, with a display name and a document type. TALA computes the
file's SHA-256 on receipt, stores the file in private object storage (never on
a blockchain), and records the document with status **Submitted**.

Before uploading, the submitter checks that the document is cleared for the
pilot (see [DATA_HANDLING.md](DATA_HANDLING.md)): no unredacted personal data,
nothing confidential, nothing that is not already disclosable.

**Recorded:** the document record and its SHA-256; an `EVIDENCE_UPLOADED`
audit entry naming the submitter's account.

**Gap:** only the `LGU Administrator` system role can upload. The pilot's
evidence submitter therefore needs an administrator account, which also lets
them create and attest packages. See separation of duties in
[ROLES.md](ROLES.md).

## 4. Review

**Who:** reviewer.

The reviewer opens each submitted document and checks it against the project
record and the milestone it is filed under: right project, right milestone,
legible, complete, cleared for disclosure. They mark it **Approved** or
**Rejected**. A rejected document is not deleted; the submitter uploads a
corrected one, which is reviewed in turn.

The reviewer also checks the encoder's project and milestone records against
the LGU's public source before the first package for that project is made.

**Recorded:** the new status; an `EVIDENCE_REVIEWED` audit entry with the
previous and resulting status and the reviewer's account.

**Pilot mode:** outside pilot mode a package can be attested from documents
that are still Submitted or were Rejected. With `TALA_PILOT_MODE=1`,
attestation is refused until every document in the package is Approved (see
[ACCESS_CONTROLS.md](ACCESS_CONTROLS.md)).

## 5. Evidence package

**Who:** system administrator acting on the reviewer's sign-off (see
[ROLES.md](ROLES.md) for why not the submitter).

A package groups the approved documents for one milestone, or for the whole
project, under a unique code (`PKG-<year>-NNN`). Codes are never reused, so a
verifier who names a package by its code gets exactly one package.

A package is fixed when it is made: the documents it lists are the ones it
commits to. To correct a package, make a new one; do not edit or delete the
records an attested package was built from (that is what made three
demonstration packages impossible to rebuild, see
[verification/FINDINGS.md](../verification/FINDINGS.md)).

**Recorded:** the package with status **Draft**; `PACKAGE_CREATED` and
`HASH_GENERATED` audit entries.

## 6. SHA-256 commitment

**Who:** TALA, automatically.

TALA builds the package's canonical JSON from the project record, the
milestone record (if any) and each document's metadata and file digest, and
hashes it with SHA-256. The rules are published as
[canonicalization v1](../spec/canonicalization/v1.md), with test vectors and
a standard-library reference implementation, so anyone can recompute the
commitment without TALA. No AI or probabilistic step is involved.

**Recorded:** the canonical JSON and its SHA-256 on the package.

## 7. Stellar Testnet attestation

**Who:** system administrator, after the reviewer confirms the package.

TALA recomputes the commitment from the current records and writes it to
Stellar Testnet: through the TALA attestation contract (Soroban) when one is
configured, otherwise as the hash memo of a transaction. The contract accepts
a package once and never lets its commitment change. TALA signs with a key
held on the server; staff never handle keys or tokens.

**Recorded:** status **Attested**, the transaction hash, ledger and explorer
link on the package and its documents; `STELLAR_ATTESTATION_PREPARED` and
`STELLAR_ATTESTATION_CONFIRMED` audit entries.

If Testnet is unreachable the attestation fails with an error and the package
stays Draft; retry later. Testnet can be reset by its operators; a
reset would remove pilot transactions, which is an accepted pilot risk (see
[RISKS.md](RISKS.md)).

## 8. Public verification

**Who:** verifier: any member of the public, an auditor, or a journalist. No
account, wallet or cryptocurrency is needed.

The verifier opens the package's verification page, from a link or the QR
code the LGU posts (for example on the project signboard). TALA rebuilds the
commitment from the current records, reads the one on Stellar, and shows one
of three results:

| Result | What the verifier is told |
|---|---|
| Verified | The package matches the commitment on Stellar |
| Tampered / mismatch | The package changed after it was attested, or its records are missing |
| Not attested | No commitment has been recorded yet |

A verifier who does not want to trust TALA's server can export a portable
bundle (staff) or follow the independent procedure in
[verification/PARTICIPANT.md](../verification/PARTICIPANT.md), which checks the
transaction on Horizon directly.

**Recorded:** a `VERIFICATION_PERFORMED` audit entry (no personal data about
the verifier).

## Exceptions

| Situation | What to do |
|---|---|
| A document was uploaded to the wrong milestone | Reviewer rejects it; submitter uploads it again to the right one |
| A project record was wrong when a package was attested | Correct the record by import, make a new package, attest it, and note in the audit log which package supersedes which. The old package will show a mismatch, which is the honest result |
| A verifier reports a mismatch | Reviewer checks the audit trail for the package and answers within the agreed response time (see [ROLES.md](ROLES.md)) |
| Testnet unreachable | Leave the package Draft and retry |
| A document must be withdrawn (privacy, legal) | System administrator removes the file from storage. The document record and the on-chain commitment stay, so the package still verifies (it commits to the file's digest, not the file), and exported bundles list the file as unavailable |

## Close-out

At the end of the pilot: export a bundle for every attested package and hand
them to the LGU; disable all pilot accounts; delete or return stored files as
agreed; record the outcome, including stakeholder feedback, in
[STAKEHOLDERS.md](STAKEHOLDERS.md).
