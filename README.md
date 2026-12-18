<div align="center">

# TALA

**Verifiable public projects**

Track public projects, milestones, and evidence with tamper-evident records.<br>
TALA anchors evidence-package integrity to Stellar and lets citizens and auditors verify records publicly, while sensitive documents stay off-chain.

[![CI](https://github.com/chelledev-ops/tala/actions/workflows/ci.yml/badge.svg)](https://github.com/chelledev-ops/tala/actions/workflows/ci.yml)
![Network: Stellar Testnet](https://img.shields.io/badge/network-Stellar%20Testnet-0B192C)
![Smart contract: Soroban](https://img.shields.io/badge/smart%20contract-Soroban-10b981)

**[talaapp.ph](https://talaapp.ph)**

</div>

---

## Why TALA

Public infrastructure projects generate milestones, approvals, and supporting documents across many offices. Once published, it is hard for the public to tell whether a record has been quietly changed.

TALA gives every evidence package a cryptographic fingerprint and records it on a public ledger. Anyone can later check that the package they are looking at is the same one that was attested. No account, wallet, or cryptocurrency is required.

## How it works

```text
 Public project ──► Milestones & evidence ──► Evidence package
                                                    │
                                                    ▼
                                     Deterministic SHA-256 commitment
                                                    │
                                                    ▼
                               TALA attestation contract on Stellar (Soroban)
                                                    │
                                                    ▼
                                     Public verification page & QR code
```

1. **Record.** LGU staff track a project's milestones and attach supporting evidence.
2. **Package.** Related evidence is grouped into a package, and TALA computes a deterministic SHA-256 commitment from its metadata and document digests.
3. **Attest.** The commitment is written to the TALA smart contract on Stellar. Each package can be attested once and the record can never be changed.
4. **Verify.** Anyone can open the package's public verification page or scan its QR code. TALA recomputes the commitment and compares it with the one recorded on-chain.

## Features

- **Project and milestone tracking:** a public timeline for each project
- **Evidence packages:** related documents grouped and fingerprinted together
- **On-chain attestation:** commitments recorded by a Soroban smart contract on Stellar
- **Public verification:** shareable verification pages and QR codes, no login or wallet needed
- **Tamper detection:** any change to a package's attested data is flagged as a mismatch
- **Role-based access:** separate administrator, reviewer, and auditor roles
- **Project and milestone editor:** create and edit records; fields an attested package commits to are locked, and every edit is audited
- **Review and Sign:** the reviewer checks a package and co-signs its attestation from their own wallet (Stellar Wallets Kit)
- **Audit trail:** a history of every attestation, review, verification, and export
- **Portable evidence bundles:** one ZIP with the files, canonical manifest, digests, and Stellar reference, verifiable offline

## Verification results

| Result | Meaning |
|---|---|
| ✅ **Verified** | The package matches the commitment recorded on Stellar. |
| ⚠️ **Tampered / mismatch** | The package has changed since it was attested. |
| ⏳ **Not attested** | No commitment has been recorded for this package yet. |

> A match shows that the package has not changed since it was attested. It does not establish that the underlying information is true, complete, or legally sufficient.

## On-chain attestation

Commitments are recorded by the **TALA attestation contract**, a Soroban smart contract in [`contracts/`](contracts/README.md):

- **Write-once:** a package's commitment can never be overwritten.
- **Permissioned writes, public reads:** only approved attesters can record commitments, and anyone can read or verify them directly on-chain.
- **Digests only:** the contract stores hashes, never documents or personal data.

## Portable evidence bundles

Signed-in staff (administrators, reviewers and auditors) can export any package as a single ZIP, from **Export bundle** on a project's packages or the Evidence Packages page. A bundle holds:

- the evidence files that were available for export
- the **canonical manifest**, whose SHA-256 is the package's commitment
- the SHA-256 of every document, and a `SHA256SUMS` file for all of the above
- the **Stellar transaction reference**: transaction hash, ledger, and contract or memo
- `verify.py`, a verifier that needs only Python

```sh
python verify.py            # offline: files, manifest and commitment agree
python verify.py --online   # also confirm the commitment on Stellar Testnet
```

Every export is recorded in the audit trail. The format is specified in [`spec/bundle/v1.md`](spec/bundle/v1.md).

## Independent verification study

[`verification/`](verification/README.md) checks that people who did not
finalize a package can rebuild it from its public records, recompute its
SHA-256 commitment, and confirm it against the attestation transaction on
Stellar Testnet. The commitment is read with the Stellar Python SDK from the
transaction's signed envelope, fetched from Horizon. A controlled change to the
package must give a mismatch.

```sh
cd backend
python study.py snapshot <package id> --out snap.json
python study.py attempt --snapshot snap.json --participant P01 --role reviewer --confirm-not-finalizer
python study.py report
```

Pilot runs and findings so far are in [`verification/FINDINGS.md`](verification/FINDINGS.md).

## Two-party attestation and the standalone verifier

New attestations can be recorded from a Stellar account that needs **both TALA's and an independent reviewer's
signature** ([spec](spec/attestation/two-party-v1.md)): TALA builds and signs the transaction, the reviewer adds
their signature in their own wallet, and the network refuses a transaction signed by one party alone.

[`verifier/`](verifier/README.md) is an MIT-licensed browser page and command-line tool that checks a bundle
against Stellar **without TALA**. It recomputes the commitment locally, reads the transaction and the account's
signer history straight from Horizon, verifies both signatures, and reports `FULL MATCH`, `MANIFEST MATCH` or
`MISMATCH` with a status for every document. It contacts only the Horizon server. Bundles carry the signed transaction and the signer history, so they can
still be checked after a Testnet reset (`SIGNED MATCH`).

```sh
node verifier/cli.mjs tala-bundle-PKG-2026-001.zip
```

[`e2e/`](e2e/README.md) holds the end-to-end evidence: 12 Testnet runs through the two-party flow, 12
verifications with TALA's website and API blocked, an 18-scenario tamper matrix, and a cross-implementation test
on every vector. How to verify, and what a match does and does not prove, is in the
[verifier guide](verification/VERIFIER_GUIDE.md).

## LGU pilot readiness

[`lgu-pilot/`](lgu-pilot/README.md) prepares a bounded pilot with one LGU
office: the workflow from project records to public verification, the
operational roles (project encoder, evidence submitter, reviewer, verifier,
system administrator), required access controls, data-handling boundaries,
assumptions, risks and prioritized next steps. Setting `TALA_PILOT_MODE=1`
switches off the demo controls and requires reviewer approval before
attestation. An access review generated from the code checks each pilot role
against the routes it can reach.

No LGU has adopted, approved or endorsed TALA. No external stakeholder
sessions have been held yet; the package has been validated internally
against representative roles.

## Open specification

The rules that turn a package into its commitment are published in [`spec/`](spec/README.md) under the **MIT License**, so anyone can build an independent verifier:

- [Canonicalization v1.0.0](spec/canonicalization/v1.md): the exact JSON encoding, payload fields and commitment
- [Test vectors](spec/canonicalization/vectors/v1) with expected canonical JSON and expected commitments
- A standard-library [reference implementation](spec/reference/tala_canonical.py)

CI checks that TALA's implementation and the reference implementation reproduce every vector.

## Privacy and data handling

- Evidence documents stay **off-chain** in private storage. Only a SHA-256 commitment is published.
- The public needs no cryptocurrency, wallet, or account to verify a record.
- Signing keys are held server-side and are never exposed to the browser.
- Hashing, attestation, and verification use deterministic logic. No AI or LLM services are involved.

## Scope

TALA is a transparency and verification layer. It does **not**:

- replace an LGU's existing project, procurement, accounting, or records-management systems
- store full evidence documents or sensitive records on a blockchain
- determine whether a document is true, legally sufficient, or proof of compliance

## Project status

TALA currently runs on **Stellar Testnet**. The application includes synthetic demonstration data; demo records are not claims about actual government projects or transactions.

## Repository

| Directory | Contents |
|---|---|
| [`frontend/`](frontend) | Web application: public project pages, verification, and staff dashboards |
| [`backend/`](backend) | API, evidence packaging, hashing, and Stellar integration |
| [`contracts/`](contracts/README.md) | Soroban attestation contract (Rust) |
| [`spec/`](spec/README.md) | Canonicalization and bundle specifications, test vectors, and reference code (MIT) |
| [`verifier/`](verifier/README.md) | Standalone verifier: browser page and CLI (MIT) |
| [`e2e/`](e2e/README.md) | End-to-end Testnet runs, blocked-network verifications, tamper matrix and demo |
| [`verification/`](verification/README.md) | Independent verification study, and the [verifier guide](verification/VERIFIER_GUIDE.md) |
| [`lgu-pilot/`](lgu-pilot/README.md) | LGU pilot-readiness and stakeholder-validation package |

---

<div align="center">

Powered by **ISLA Camp Center, Inc.**

</div>
