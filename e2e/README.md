# End-to-end tests, verifier guide and demo

Evidence that TALA's two-party attestation, portable bundle and standalone verifier work together on Stellar
Testnet, and that a TALA record can be checked without TALA.

| Result | Where |
|---|---|
| 12 end-to-end Testnet runs through the two-party flow, 12 of 12 passed | [TEST_LOG.md](TEST_LOG.md), [`runs/`](runs), [`bundles/`](bundles) |
| 12 verifications with TALA's website and API blocked, 0 requests to TALA | [TEST_LOG.md](TEST_LOG.md#verifications-with-tala-blocked), [`blocked/`](blocked) |
| Tamper matrix, 18 of 18 scenarios as expected | [TAMPER_MATRIX.md](TAMPER_MATRIX.md), [`tamper/`](tamper) |
| Python and JavaScript implementations on every published vector, 16 of 16 agree | [CROSS_IMPLEMENTATION.md](CROSS_IMPLEMENTATION.md) |
| Verifier guide | [../verification/VERIFIER_GUIDE.md](../verification/VERIFIER_GUIDE.md) |
| Demo video (about 4 minutes) | recorded with [`demo/record_demo.mjs`](demo/record_demo.mjs) |

## Reproduce

```sh
# Testnet keys and the two-party account (once). Secrets go to e2e/.secrets/, never committed.
python e2e/setup_two_party.py

# Local services and the pilot-mode backend with two-party attestation on
docker compose -f e2e/compose.yml up -d
python e2e/stack.py            # writes e2e/.secrets/backend.env, creates the bucket, seeds demo projects
python e2e/stack.py --serve    # backend on http://127.0.0.1:8011 (leave running)

python e2e/run_e2e.py --runs 10    # end-to-end runs → runs/, bundles/
python e2e/blocked_verify.py       # verifications with TALA blocked (needs Docker) → blocked/
python e2e/tamper.py               # tamper matrix, including real single-signer submissions → tamper/
python e2e/cross_impl.py           # backend vs reference vs JavaScript on every vector
python e2e/report.py               # TEST_LOG.md

PLAYWRIGHT=/path/to/playwright/index.mjs node e2e/demo/record_demo.mjs out/   # demo video
```

## Limits

- The runs used a local pilot-mode backend (MongoDB and S3-compatible storage in Docker), not talaapp.ph.
- The reviewer's key sat in `e2e/.secrets/reviewer.env`, standing in for the reviewer's wallet. TALA's backend
  received only the signed transaction, never the key. One tester operated both roles. TALA's web interface has no
  wallet signing step yet.
- Stellar Testnet is reset from time to time; these transactions and the account history disappear at a reset.
- A match shows a bundle is unchanged since both parties recorded it. It does not show the information is true.
