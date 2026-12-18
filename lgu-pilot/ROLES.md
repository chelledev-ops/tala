# Operational roles

A pilot needs five operational roles. They describe what a person *does* in
the workflow; they are not job titles, and one LGU position may hold one of
them. The positions named are examples of who typically does this work in a
Philippine LGU, used for planning and internal validation. They do not mean
that any LGU or office has agreed to take part.

| Role | Does | Example position | Accounts |
|---|---|---|---|
| **Project encoder** | Prepares project and milestone records exactly as the LGU publishes them (workflow stages 1–2) | Engineering assistant, project monitoring staff | 1–2 |
| **Evidence submitter** | Uploads supporting documents against milestones and confirms each is cleared for disclosure (stage 3) | Project engineer, site inspector | 1–2 |
| **Reviewer** | Approves or rejects each document, checks records against the public source, signs off a package before attestation, answers mismatch reports (stage 4) | Municipal/city engineer or designated supervisor | 1–2 |
| **Verifier** | Checks a package against Stellar; for the pilot, also exports bundles and reads the audit trail (stage 8) | Internal audit, planning and development office; the public needs no account | 1 staff, unlimited public |
| **System administrator** | Loads records, creates and attests packages on the reviewer's sign-off, manages accounts, keys and configuration, runs close-out (stages 5–7) | ICT officer, or the TALA team during the pilot | 1 |

## Responsibilities that must not be combined

| Pair | Why |
|---|---|
| Evidence submitter and reviewer | Nobody approves their own upload |
| Reviewer and system administrator | The person who signs off a package is not the one who attests it |
| Project encoder and reviewer | Records are checked by someone who did not enter them |
| Anyone who finalized a package and the independent verifier for it | Matches the independence rule of the [verification study](../verification/README.md) |

## Response times during the pilot

| Event | Who | Within |
|---|---|---|
| Document submitted | Reviewer decides | 3 working days |
| Package signed off | System administrator attests | 2 working days |
| Mismatch reported by a verifier | Reviewer acknowledges | 2 working days |
| Suspected account compromise | System administrator disables the account | same day |

## How the roles map to TALA today

TALA has three staff roles: `LGU Administrator`, `LGU Reviewer` and
`Auditor`. Public pages need no account.

| Operational role | TALA role in the pilot | Fit |
|---|---|---|
| Project encoder | `LGU Administrator` | Partly fits: the project and milestone editor (**Records**) creates and edits records, refuses changes to fields an attested package commits to, and audits every edit. **Gap:** no separate encoder account, so an encoder can also package and attest |
| Evidence submitter | `LGU Administrator` | **Gap.** Upload is administrator-only, so a submitter can also create and attest packages |
| Reviewer | `LGU Reviewer` | Fits: can approve/reject evidence, export bundles and read the audit trail; cannot upload, package or attest |
| Verifier (staff) | `Auditor` | Fits: can export bundles and read the audit trail; cannot change anything |
| Verifier (public) | no account | Fits: verification pages and QR codes are public |
| System administrator | `LGU Administrator`, plus access to the server's configuration and Stellar key | Fits, but shares its TALA role with the submitter |

Until TALA has a separate submitter role, the pilot keeps the separation of
duties by procedure: the submitter's administrator account is used only for
uploads, and the audit trail is checked weekly for any `PACKAGE_CREATED` or
`STELLAR_ATTESTATION_CONFIRMED` entry made by a submitter's account. The
routes each TALA role can reach are listed in
[ACCESS_REVIEW.md](ACCESS_REVIEW.md), generated from the code.
