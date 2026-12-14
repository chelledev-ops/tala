# Operational risks

Likelihood and impact are rated Low / Medium / High for a pilot run as
described in [SCOPE.md](SCOPE.md), with pilot mode on.

| # | Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|---|
| R1 | **A verification is read as proof that a project is sound or lawful** | High | High | Every verification page says a match only shows the package is unchanged; the same sentence in onboarding and in any LGU posting; never use "certified" or "approved" | TALA team |
| R2 | **The pilot is presented as LGU endorsement of TALA** | Medium | High | Written pilot terms (A8); no LGU seal or logo on TALA pages; this package's non-endorsement statement in every external document | TALA team |
| R3 | A document with personal data is uploaded | Medium | High | Submitter checklist ([DATA_HANDLING.md](DATA_HANDLING.md)); reviewer rejects; withdrawal procedure in [WORKFLOW.md](WORKFLOW.md) | Submitter, reviewer |
| R4 | One person uploads, packages and attests (submitter has an administrator account) | Medium | Medium | Weekly audit-trail check ([ROLES.md](ROLES.md)); a separate submitter role is the first technical next step | System administrator |
| R5 | Testnet is reset or unavailable | Low | Medium | Bundles hold the commitment and transaction reference; packages can be re-attested; failures leave packages Draft, nothing half-written | TALA team |
| R6 | Record corrected after attestation shows as "tampered" and alarms the public | Medium | Medium | Correction procedure (new package, audit note); a "superseded" label is a next step | Reviewer |
| R7 | A staff account is compromised | Low | High | Named accounts, strong passwords, 12-hour sessions, rotate JWT secret to sign everyone out; no MFA yet (gap) | System administrator |
| R8 | Records deleted from the database so packages cannot be rebuilt | Low | High | No delete route exists; database access limited to the system administrator; daily backups | System administrator |
| R9 | Staff time runs out and the pilot stalls | Medium | Low | Bound to 3 projects and 8 weeks; one project is enough to learn from | Reviewer |
| R10 | The public verification and pilot-request routes are abused (scripted calls fill the audit trail or inbox) | Low | Low | Rate limiting at the reverse proxy; the pilot-request form can be switched off during the pilot | System administrator |
| R11 | Project records entered with small differences from the public source | Medium | Medium | Reviewer checks records before the first package; import file kept with the pilot | Encoder, reviewer |
| R12 | Expectations that TALA replaces existing systems | Medium | Medium | Scope page in onboarding; TALA runs beside current processes | TALA team |
