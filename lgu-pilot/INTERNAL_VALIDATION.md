# Internal validation against representative LGU roles

Run on 2026-12-14 by the TALA team. **No LGU staff or other external
participants took part.** This checks that the workflow, roles and controls
in this package hold together in the code. It does not show that an LGU
could or would run the pilot.

## Method

| Check | How | Where |
|---|---|---|
| Route access per role | Each pilot role's needs and must-nots ([roles.json](roles.json)) compared with the access the code grants every route | `backend/pilot_readiness.py` → [ACCESS_REVIEW.md](ACCESS_REVIEW.md); CI fails if it goes stale |
| Access pinned | Who can call each of the 21 API routes, asserted route by route | `backend/tests/test_access_matrix.py` |
| Workflow end to end | Stages 3–8 of [WORKFLOW.md](WORKFLOW.md) run through the real app in pilot mode, with separate accounts for submitter, reviewer, system administrator and staff verifier, plus an anonymous public verifier. At each step, every role that must be refused is tried | `backend/tests/test_pilot_walkthrough.py` |
| Pilot-mode controls | Demo routes refused, attestation gated on review, packages not marked demo | `backend/tests/test_pilot_mode.py` |
| Review decisions | Only Approved or Rejected accepted, only from the reviewer | `backend/tests/test_review_decision.py` |
| Rebuild by non-finalizers | Already covered by the [verification study](../verification/README.md) tooling and its pilot runs | `verification/` |

Stellar and object storage are faked in the walkthrough; the live Testnet
path is covered separately by the verification study.

## Results

| Stage | Role | Result |
|---|---|---|
| 1–2 Project and milestone records | Project encoder | **Gap.** No route exists; records must be loaded by the system administrator (2 MISSING in the access review) |
| 3 Evidence submission | Evidence submitter | Works. Reviewer, verifier and public are refused |
| 4 Review | Reviewer | Works. Submitter, verifier and public are refused; other decision values are rejected |
| 5–6 Package and SHA-256 | System administrator | Works. Reviewer, verifier and public are refused |
| 7 Attestation | System administrator | Works, and in pilot mode only after every document is approved. Reviewer, verifier and public are refused |
| 8 Public verification | Public verifier | Works without an account. A later change to a record shows as a mismatch |
| 8 Bundle export | Staff verifier | Works, and the bundle verifies offline. The public is refused |
| Audit | All | Every step is recorded against the account that took it |
| Separation of duties | Submitter vs. administrator | **Gap.** The submitter's account can package and attest (2 EXPOSED in the access review; pinned by a test so a fix is noticed) |

Access review total: **30 of 34 checks pass; the 4 that do not are the two
gaps above.**

> **Update, 2026-12-18.** A project and milestone editor was added (the **Records** screen and
> `POST`/`PATCH` routes), closing the encoder gap. The access review now reads **34 of 37**: the three
> remaining items are one gap, the shared administrator account (the encoder and submitter can also package
> and attest). See [ACCESS_REVIEW.md](ACCESS_REVIEW.md). The validation above is otherwise as run on 2026-12-14.

## Issues found and fixed during validation

1. A review decision could be any text and was stored as the document's
   status. Now only Approved or Rejected are accepted.
2. Packages could be attested with unreviewed or rejected documents. Pilot
   mode now refuses this.
3. The tamper demo routes and the demo accounts on the sign-in page would
   have been present on a pilot deployment. Pilot mode removes them.
4. New packages were always marked as demo data. In pilot mode they are not.
5. The evidence download checked sign-in inside the route, so the access
   could not be read from the code. It now uses the shared dependency.

## Not validated

- Whether staff find the workflow workable, or residents understand the
  results (needs [stakeholder sessions](STAKEHOLDERS.md)).
- Deployment controls that live outside the code: HTTPS, CORS origin,
  backups, bucket privacy, account hygiene. These are checklist items in
  [READINESS_CHECKLIST.md](READINESS_CHECKLIST.md).
- Load, availability, and behaviour on slow connections.
