# End-to-end tests, verifier guide and demo

Evidence that TALA's two-party attestation, portable bundle and standalone verifier work together on Stellar
Testnet, and that a TALA record can be checked without TALA.

| Result | Where |
|---|---|
| 15 end-to-end Testnet runs through the two-party flow, 15 of 15 passed | [TEST_LOG.md](TEST_LOG.md), [`runs/`](runs), [`bundles/`](bundles) |
| 12 verifications with TALA's website and API blocked, 0 requests to TALA | [TEST_LOG.md](TEST_LOG.md#verifications-with-tala-blocked), [`blocked/`](blocked) |
| Tamper matrix, 18 of 18 scenarios as expected | [TAMPER_MATRIX.md](TAMPER_MATRIX.md), [`tamper/`](tamper) |
| Python and JavaScript implementations on every published vector, 16 of 16 agree | [CROSS_IMPLEMENTATION.md](CROSS_IMPLEMENTATION.md) |
| Bundles still verify after a Testnet reset, 15 of 15 checks as expected | [RESET_CHECK.md](RESET_CHECK.md), [`reset/`](reset) |
| Browser walkthrough of the editor and Review and Sign, passed | [ui/](ui/README.md) |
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
python e2e/reset_check.py          # bundles against a Horizon that has forgotten everything → reset/
node e2e/ui/walkthrough.mjs        # browser walkthrough (build the frontend first; see the script)
python e2e/report.py               # TEST_LOG.md

PLAYWRIGHT=/path/to/playwright/index.mjs node e2e/demo/record_demo.mjs out/   # demo video
```

## Limits

| Limit | Status (2026-12-18) |
|---|---|
| **Who held the reviewer key.** It sat in `e2e/.secrets/reviewer.env` on the test machine, standing in for the reviewer's wallet; TALA's backend only ever received the signed transaction. It was not held by a separate tester, as the SOW asks. | Still a limit. The app now has the wallet step, but the recorded runs signed with the key file. |
| **No wallet step in the app.** | Built: the reviewer's *Review and Sign* page with Stellar Wallets Kit. Approving inside a wallet extension was not automated. |
| **Local backend.** The runs went through a local copy of TALA's backend, not talaapp.ph. | Still a limit. |
| **Testnet resets.** Testnet is reset from time to time, and these records disappear when it does. | Partly solved: two-party bundles carry a proof and verify as `SIGNED MATCH` after a reset. The ledger's confirmation that the network accepted the transaction does not survive. |

A match shows a bundle is unchanged since both parties recorded it. It does not show the information is true.
