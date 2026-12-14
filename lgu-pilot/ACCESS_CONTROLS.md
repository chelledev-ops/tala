# Required access controls

What must be true of accounts, keys and configuration before a pilot starts.
Each control says whether TALA enforces it today, enforces it in pilot mode,
or whether it rests on procedure. The route-by-route access is in
[ACCESS_REVIEW.md](ACCESS_REVIEW.md), generated from the code and checked in CI.

## Configuration

| Control | How |
|---|---|
| Pilot mode on | Backend `TALA_PILOT_MODE=1` and frontend built with `REACT_APP_PILOT_MODE=1`. This refuses the tamper demo routes, refuses attestation until a reviewer approved every document in the package, marks new packages as real records, and removes the demo accounts from the sign-in page |
| Separate deployment | The pilot runs on its own database, storage bucket and Stellar key, never on the public demo site |
| Testnet only | Enforced: the backend refuses any Horizon URL or passphrase other than Testnet's |
| CORS | `CORS_ORIGINS` set to the pilot frontend's origin only (the default is `*`) |
| JWT secret | A new random secret of at least 32 bytes for the pilot; rotating it signs everyone out |
| HTTPS | Frontend and API served over HTTPS only |

## Accounts

| Control | Status |
|---|---|
| One named account per person; no shared logins | Procedure. TALA seeds exactly three accounts from the environment, one per role; pilot accounts are created by the system administrator in the database |
| Demo accounts removed | Procedure. The seeded demo identities and the passwords printed on the demo site must not exist on the pilot deployment |
| Strong passwords, set by the holder | Procedure; TALA has no password-change screen or policy check |
| Least privilege | Enforced per route (see the access review). Gap: the evidence submitter needs `LGU Administrator`, which can also package and attest |
| Sessions expire | Enforced: tokens last 12 hours. Gap: no sign-out on the server and no revocation; disabling an account takes effect when its token expires, unless the JWT secret is rotated |
| Multi-factor sign-in | Gap: not available. Accepted for a Testnet pilot with non-confidential documents only |
| Account review | Procedure: weekly, the system administrator lists accounts and the reviewer checks the audit trail for package or attestation actions by a submitter's account |

## Keys and storage

| Control | Status |
|---|---|
| Stellar signing key on the server only | Enforced; never sent to the browser |
| Pilot key is a Testnet key with no other use | Procedure |
| Contract attesters | If the Soroban contract is used, only the pilot backend's key is an attester; the contract admin key is kept offline by the TALA team |
| Evidence storage private | Enforced: files are served only to signed-in staff through the API; the bucket must not be public |
| Backups | Procedure: daily database backup kept for the pilot's duration, deleted at close-out |

## Audit

Every upload, review, package, attestation, export and public verification
writes an audit entry with the acting account and role. The audit trail is
readable by staff roles only and has no delete route. It is not
tamper-evident itself: someone with database access could change it, which
is why database access is limited to the system administrator.
