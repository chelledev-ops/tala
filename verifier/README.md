# TALA standalone verifier

Checks a TALA evidence bundle against Stellar without TALA. It recomputes the
package's commitment on your machine, following the published
[canonicalization specification](../spec/canonicalization/v1.md), and reads the
attestation transaction, its signatures and the account's signer history
straight from a public Horizon server. It never contacts TALA's website or
API, so it keeps working when they are offline or blocked.

Released under the [MIT License](LICENSE). No dependencies: Node.js 20 or
later for the command line, or any current browser for the web page.

```sh
node cli.mjs tala-bundle-PKG-2026-001.zip            # or open index.html from any static web server
```

| File | What it is |
|---|---|
| `cli.mjs` | The command line (`--json`, `--offline`, `--horizon=`, `--allow-single-party`) |
| `index.html`, `app.js`, `style.css` | The browser page; host it anywhere, e.g. GitHub Pages |
| `src/canonical.js` | Canonicalization v1, written independently of TALA's Python |
| `src/stellar.js` | Horizon reads, envelope and signature checks, signer history at a ledger |
| `src/verify.js` | The checks and the result: `FULL MATCH`, `MANIFEST MATCH`, `SIGNED MATCH` (from the bundle's proof when the ledger has no record, e.g. after a Testnet reset), `MISMATCH`, `NOT ATTESTED` |
| `test/` | `npm test`: every published vector, ZIP reading, and tamper cases on real signed transactions |

How to use it and what a match proves: [verifier guide](../verification/VERIFIER_GUIDE.md).
The checks are specified in [two-party attestation v1](../spec/attestation/two-party-v1.md).
