# Data-handling boundaries

What may enter a pilot, where each kind of data goes, who can see it, and
when it is deleted. The Data Privacy Act of 2012 (Republic Act No. 10173)
applies to any personal data involved; the LGU's data protection officer
should confirm these boundaries before onboarding.

## What goes where

| Data | Stored | Visible to | Public on Stellar |
|---|---|---|---|
| Project and milestone records | TALA database | Everyone (public pages) | No; only inside a package's SHA-256 |
| Document metadata (name, type, date, status, SHA-256 of the file) | TALA database | Everyone | No; only inside a package's SHA-256 |
| Document files | Private object storage | Signed-in staff only | Never |
| Package commitment (SHA-256), package and project ids | TALA database and Stellar Testnet | Everyone | **Yes, permanently** |
| Staff accounts (name, e-mail, role, password hash) | TALA database | System administrator | No |
| Audit trail (account e-mail, role, action, time) | TALA database | Staff roles | No |
| Pilot-request form (name, position, organization, e-mail, message) | TALA database | `LGU Administrator` | No |

Anything written to Stellar cannot be removed. TALA writes only digests and
identifiers, and a SHA-256 does not reveal the document it was computed from.
Package and project ids are random UUIDs or codes, not names.

## What may be uploaded

Only documents that the LGU already publishes or would release on request,
for example under its full-disclosure obligations. Before upload, the
evidence submitter confirms each document:

- contains no personal data beyond what is already public (names of
  signatories and contractors as they appear in public postings are allowed;
  home addresses, ID numbers, signatures of private persons, photos in which
  private persons can be identified are not, unless redacted);
- is not classified, confidential, or under legal hold;
- is the final version the office stands behind.

**Document names and types are public**, even though files are not. Do not
put personal data in a document's display name.

## Retention and deletion

| Data | Kept until |
|---|---|
| Evidence files | Close-out, then returned to the LGU in bundles and deleted from storage, unless the LGU asks in writing to keep the pilot running |
| Database (records, audit trail, accounts) | Close-out plus 30 days, then deleted; bundles keep what is needed to verify later |
| Pilot-request entries | 12 months, or earlier on request of the person |
| Stellar commitments | Permanent; nothing to delete |

## Not allowed in the pilot

- Uploading the documents of a project that is under investigation or dispute.
- Using production government systems' credentials in TALA.
- Copying pilot data to the public demo site or into this repository. The
  synthetic demonstration data must stay separate from pilot data.
- Any analysis of documents by AI or third-party services.
