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

**Recorded:** the project record. Entering it is not yet audited.

**Gap:** TALA has no screen or API for creating or editing projects. In the
pilot the system administrator loads the encoder's records with a reviewed
import, as `backend/seed_data.py` does for the demonstration data. A record
change after a package is attested makes that package verify as a mismatch,
which is correct, so corrections must go through a new package (stage 5).

## 2. Milestones

**Who:** project encoder. **Checked by:** reviewer.

The encoder adds the milestones the LGU already reports for the project (for
example mobilization, 50% accomplishment, completion and turnover), with their
order, target dates and status. A milestone scopes a package: a
milestone-level package commits the milestone record together with the
project record.

**Recorded:** the milestone record.

**Gap:** as for projects, milestones are loaded by the system administrator;
there is no milestone editor.
