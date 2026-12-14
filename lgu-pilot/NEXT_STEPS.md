# Prioritized next steps

Ordered by what most blocks a practical pilot. "Blocks" means the pilot
should not start without it.

| # | Step | Why | Blocks | Kind |
|---|---|---|---|---|
| 1 | Hold stakeholder sessions with at least one engineering office and one group of public verifiers, using [STAKEHOLDERS.md](STAKEHOLDERS.md) | Nothing in this package has been tested with real LGU staff or residents | Yes | People |
| 2 | Add an `Evidence Submitter` TALA role that can upload and download but not package or attest | Closes the separation-of-duties gap (R4); the 2 EXPOSED checks in [ACCESS_REVIEW.md](ACCESS_REVIEW.md) | Yes | Technical |
| 3 | Add project and milestone editing for a `Project Encoder` role, with every change audited | Closes the 2 MISSING checks; removes the database import from the workflow | No (import works for 3 projects) | Technical |
| 4 | Account management in the app: create, disable, reset password, with audit entries | Accounts are now made in the database; disabling relies on token expiry | Yes | Technical |
| 5 | Server-side session revocation | A disabled account keeps access for up to 12 hours (R7) | No | Technical |
| 6 | Label a package as superseded by a newer one | A corrected record otherwise shows only as "tampered" (R6) | No | Technical |
| 7 | Agree written pilot terms with a participating LGU, if one chooses to take part after step 1 | A8, A9, R2 | Yes | Process |
| 8 | Deploy a separate pilot environment and work through [READINESS_CHECKLIST.md](READINESS_CHECKLIST.md) | Technical conditions | Yes | Technical |
| 9 | Run the independent verification study with real participants ([verification/](../verification/README.md)) | Shows non-finalizers can verify packages; no attempts recorded yet | No | People |
| 10 | Multi-factor sign-in | Accepted as a gap for Testnet with non-confidential documents only | No | Technical |

Steps 2, 4 and 8 can be done now. Step 7 depends on step 1, and on an LGU
deciding for itself to take part.
