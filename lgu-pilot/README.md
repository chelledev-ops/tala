# LGU pilot-readiness and stakeholder-validation package

This folder prepares a **bounded pilot** of TALA with a local government unit
(LGU). It sets out the workflow a pilot would follow, the people who would run
it, the controls and data-handling boundaries it needs, the risks, and what has
to happen before a pilot can start.

> **No LGU has adopted, approved or endorsed TALA.** Nothing in this folder
> says otherwise. Where it describes LGU offices, positions or roles, it
> describes *representative* roles used to plan and test a pilot, not a
> partner. Stakeholder feedback is recorded only from people who actually took
> part, and the record says when there is none.

## Status (2026-12-14)

- The pilot workflow, roles, controls, assumptions and risks are documented.
- Internal validation against representative LGU roles has been run:
  34 of 37 access checks pass, and the full workflow passes end to end in
  pilot mode. The 3 failing checks come from one known gap: there is no
  separate encoder or submitter account, so both share the administrator
  role. The project and milestone editor, a gap before, was added on
  2026-12-18.
- **No external stakeholder sessions have been held.** Outreach materials are
  ready; the feedback log is empty.

## Contents

| File | What it covers |
|---|---|
| [SCOPE.md](SCOPE.md) | What a pilot includes and excludes, its size and duration, and how it ends |
| [WORKFLOW.md](WORKFLOW.md) | Project records, milestones, evidence submission, review, package, SHA-256, Stellar Testnet attestation, public verification; exceptions and close-out |
| [ROLES.md](ROLES.md) | Project encoder, evidence submitter, reviewer, verifier, system administrator; separation of duties; mapping to TALA's roles |
| [roles.json](roles.json) | The same roles, machine-readable, checked against the code |
| [ACCESS_REVIEW.md](ACCESS_REVIEW.md) | Generated: what each role can and cannot reach, route by route |
| [ACCESS_CONTROLS.md](ACCESS_CONTROLS.md) | Required controls for configuration, accounts, keys, storage and audit |
| [DATA_HANDLING.md](DATA_HANDLING.md) | What may be uploaded, where data goes, who sees it, retention |
| [ASSUMPTIONS.md](ASSUMPTIONS.md) | What the plan depends on, and what it does not assume |
| [RISKS.md](RISKS.md) | Operational risk register with mitigations and owners |
| [STAKEHOLDERS.md](STAKEHOLDERS.md) | Who to involve, outreach and feedback logs, [templates](templates) |
| [INTERNAL_VALIDATION.md](INTERNAL_VALIDATION.md) | How the package was checked against representative roles, and the results |
| [READINESS_CHECKLIST.md](READINESS_CHECKLIST.md) | People, process and technical conditions to tick before starting |
| [NEXT_STEPS.md](NEXT_STEPS.md) | Prioritized steps toward a practical pilot |

## Pilot mode

A pilot deployment sets `TALA_PILOT_MODE=1` on the backend and builds the
frontend with `REACT_APP_PILOT_MODE=1`. This removes the tamper demo and the
demo accounts, refuses attestation until a reviewer approved every document,
and stops marking new packages as demo data.

```sh
cd backend
python pilot_readiness.py            # regenerate ACCESS_REVIEW.md
python pilot_readiness.py --check    # CI: fail if it is stale
pytest tests/test_pilot_walkthrough.py tests/test_pilot_mode.py
```
