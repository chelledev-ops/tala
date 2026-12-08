# Findings so far

Status on 2026-12-08: the procedure, tooling and pilot runs are complete.
**No independent participant attempts have been recorded yet.** The
requirement of at least 10 attempts by people who did not finalize the
packages is open. It is met only by real participants following
[PARTICIPANT.md](PARTICIPANT.md) and adding their records to
[`attempts/`](attempts). Everything below comes from 25 pilot runs by the
tooling author (see [REPORT.md](REPORT.md)). Pilot runs check that the
procedure works and are not counted as independent verification.

## Pilot outcomes

| Packages | Result |
|---|---|
| PKG-2026-001, 002, 003, 008, 010 (`9526e7da`) | Rebuilt from public records; SHA-256 equals the hash memo of the attestation transaction on Testnet (`MATCH`), in both pilot passes |
| Same five, with `document_digest` | `MISMATCH`, as expected |
| PKG-2026-001, with each of the other five modifications | `MISMATCH`, as expected |
| PKG-2026-001, with `reorder_records` (control) | `MATCH`, as expected |
| PKG-2026-004 | `MISMATCH`: a known, seeded demo tamper (exception 1) |
| PKG-2026-009, 010 (`91aa4e76`), 011 | `NOT_RECONSTRUCTABLE`: document records deleted (exception 2) |

Out of 25 runs, 21 ended as expected. The other 4 are the known exceptions
below, which is why those packages are marked `excluded` in
[study.json](study.json).

## Exceptions

1. **PKG-2026-004 is deliberately tampered.** `seed_data.py` prefixes one of
   its document names with `[TAMPERED]` after attesting it, for the tamper
   demonstration. The rebuilt hash (`26886d7b…`) differs from the one on
   Stellar (`956afcef…`), so verification correctly reports a mismatch. The
   audit trail recorded this as `EVIDENCE_REVIEWED`, which made a deliberate
   demo change look like an ordinary review (fix 2).
2. **Three packages reference deleted document records.** PKG-2026-009,
   PKG-2026-010 (`91aa4e76`) and PKG-2026-011 were attested with 3, 4 and 5
   documents. Today only one of those document records exists, in any
   project. TALA offers no delete endpoint, so they were removed directly
   from the database. Without the records nobody can rebuild these packages,
   but their commitments are still on Stellar. TALA's own verification page
   reported them as tampered and showed "1 document(s) committed", which
   understated what was attested (fix 3).
3. **Two packages share the code PKG-2026-010.** Codes were the package count
   plus one, so after a deletion a later package was given a code already in
   use. A verifier who names a package by code could rebuild the wrong one.
   `study.py snapshot` refuses an ambiguous code and asks for the id (fix 1).
4. **Windows console encoding.** The first report run failed on Windows with
   `UnicodeEncodeError`, because the console code page cannot print ✅ or —.
   `study.py` now writes UTF-8 (fixed in the tooling).

No lookups failed, and no run raised an exception from Horizon or the SDK. On
every run evidence.py and the reference implementation agreed. In every
lookup, Horizon's `memo` field agreed with the memo inside the signed envelope.

## Reproducibility observations

- **Across fetches.** The second pilot pass fetched every in-scope package's
  records again. The records gave the same snapshot digest and the same
  commitment as the first pass.
- **Across implementations.** On every reconstructable run, `evidence.py` and
  the standard-library reference implementation produced the same SHA-256.
- **Across order.** Reversing the order of documents and evidence changed
  nothing (`reorder_records`). Each controlled modification gave a different
  hash from every other.
- **On-chain reads.** For every transaction, the commitment was taken from
  the signed envelope, checked against the requested transaction hash, and
  read from a Horizon that reported the Testnet passphrase.
- **Environments.** All pilot runs used one environment: Windows, Python
  3.14.0, stellar-sdk 12.2.0. Variation across environments is still to be
  observed: participant records capture OS, Python and SDK versions so the
  report can compare them. The median run took 1.5 s, the longest 2.4 s,
  almost all of it Horizon.
- **Not covered.** All nine live attestations used the memo method. Soroban
  `attest` decoding is tested against envelopes built as TALA builds them, but
  no live Soroban attestation exists to rebuild.

## In-scope fixes

| # | Fix | Where |
|---|---|---|
| 1 | New packages get the code after the highest in use; a code already in use is refused (409) | `server.py` `next_package_code`, `tests/test_package_codes.py` |
| 2 | The tamper demo is audited as `DEMO_TAMPER_APPLIED` / `DEMO_TAMPER_RESTORED` | `server.py`, `seed_data.py`, `tests/test_demo_tamper_audit.py` |
| 3 | `/api/verify` counts committed documents and lists `missing_document_ids`; the verification page says when records are gone | `server.py`, `VerifyPage.jsx`, `tests/test_verify_missing_records.py` |
| 4 | Study command line prints UTF-8 on Windows | `study.py` |

Fixes 1–3 change code only. The live records are unchanged: PKG-2026-004
stays tampered by design, the deleted document records are not restored, and
the duplicate PKG-2026-010 code remains on the existing package. Fix 1 applies
to new packages. Fix 2 applies to new tamper/restore actions. Fix 3 takes
effect when the backend is redeployed.
