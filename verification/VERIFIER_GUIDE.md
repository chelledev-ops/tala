# Verifying a TALA record without TALA

This guide is for anyone holding a TALA evidence bundle: an auditor, a reviewer, a journalist, a grant program.
It explains how to check the bundle against Stellar with open-source code, what the verifier checks, and what a
match does and does not prove. You need no TALA account, no wallet and no cryptocurrency.

## 1. What you need

- **The bundle**: a ZIP named `tala-bundle-<package code>.zip`, exported from TALA by an administrator, reviewer
  or auditor. It holds the canonical manifest, the SHA-256 of every document, the documents you are allowed to
  hold, and the Stellar transaction that recorded the package.
- **The verifier**: the [`verifier/`](../verifier) folder of the TALA repository (MIT License). Either
  - the **web page** (`verifier/index.html`), which anyone can host, for example on GitHub Pages, or open from a
    local web server, or
  - the **command line** (`verifier/cli.mjs`), which needs Node.js 20 or later and nothing else.
- **A Horizon server** for Stellar Testnet. The default is `https://horizon-testnet.stellar.org`, run by the
  Stellar Development Foundation. You can use any other, including your own.

The verifier contacts the Horizon server and nothing else. It cannot contact TALA: it refuses any request to a host
other than the Horizon server it was given, and lists every request it made in its output.

## 2. Run it

### Command line

```sh
git clone https://github.com/chelledev-ops/tala.git
node tala/verifier/cli.mjs tala-bundle-PKG-2026-001.zip
```

Options:

| Option | Effect |
|---|---|
| `--horizon=https://…` | Read Stellar from another Horizon server |
| `--json` | Machine-readable output |
| `--offline` | Local checks only; nothing is compared with Stellar |
| `--allow-single-party` | Accept bundles attested by TALA alone (made before two-party attestation) |

The exit status is 0 for `FULL MATCH`, `MANIFEST MATCH`, `SIGNED MATCH` or `NOT ATTESTED`, and 1 for `MISMATCH`.

### Web page

Serve the `verifier/` folder with any static web server, for example `python -m http.server` inside it, open the
page, and choose or drop the bundle. The bundle never leaves your browser.

### Python, without Node.js

Every bundle also contains `verify.py`, which needs only Python 3.9+:

```sh
python verify.py --online
```

It checks the files, the manifest and the commitment on Stellar. For two-party bundles it does not check the two
signatures; use the standalone verifier for that.

## 3. What the verifier checks

1. **The files.** Every file listed in `SHA256SUMS` matches its digest.
2. **The manifest.** `manifest.json` is in the exact canonical form of the
   [canonicalization specification](../spec/canonicalization/v1.md). Its SHA-256 is the package's **commitment**.
3. **Each document.** Every document file provided matches the SHA-256 the manifest commits to. A document file
   that the manifest does not commit to was never attested and is reported as a mismatch.
4. **The transaction.** The transaction named in the bundle is fetched from Horizon. It must have succeeded, and its
   hash memo and its `manage_data` entry must both equal the commitment the verifier computed. The verifier
   recomputes the transaction's hash from the signed envelope and checks it is the hash Horizon reported.
5. **Both signatures.** Each signature in the envelope is checked with Ed25519 against the transaction hash.
6. **The signers at that time.** The verifier rebuilds the attestation account's signers and thresholds as they
   were just before the transaction, from the account's history on Horizon, never from its current signers. It
   requires that the account needed two signers then (master key weight 0, two keys whose weights reach the
   threshold only together), that both signed, and that they are the TALA and reviewer keys the bundle names.
   A later change of signers does not change the result for an earlier attestation.

The rules are specified in [two-party attestation v1](../spec/attestation/two-party-v1.md).

## 4. Results

| Result | Meaning |
|---|---|
| **FULL MATCH** | Every document is present and unchanged, the manifest matches the commitment on Stellar, and both required signatures are valid. |
| **MANIFEST MATCH** | The manifest matches Stellar and both signatures are valid, but one or more document files were not in the bundle, for example because you are not authorized to hold them. Those documents are listed as "hash recorded, file not checked". This is a lower level of assurance: the manifest was co-signed, but the missing files were not checked. |
| **MISMATCH** | A file differs from its hash, the manifest differs from the commitment on Stellar, a signature is invalid, or the two required signers did not both sign. The failed checks say which. |
| **SIGNED MATCH** | Horizon has no record of the transaction, for example after a Testnet reset, or you ran `--offline`. The bundle's proof (the signed transaction and the account's signer history, recorded by TALA when the attestation was accepted) shows that both keys signed a transaction carrying this commitment. This is weaker than a match on the ledger: it does not show the network accepted the transaction, and the signer history is TALA's record of the ledger. Confirm the two keys independently (§6). |
| **NOT ATTESTED** | The bundle names no Stellar transaction, so there is nothing to compare with. |

Every document is reported as **verified**, **not provided**, **mismatch** or **not in manifest**.

## 5. What a match proves, and what it does not

A match proves that **the bundle you hold is the one TALA and the reviewer recorded on Stellar Testnet** at the
ledger shown: no document in it was changed, added or removed, and no project, milestone or document detail in
the manifest was edited since. Because the account needs both signatures, TALA could not have recorded or
replaced the commitment alone.

A match does **not** prove:

- that the information in the package is **true or complete**, or that the documents are authentic. It proves
  only that they have not changed since they were recorded;
- that the project was carried out as reported, or that an LGU **approved** it;
- that a document is **legally sufficient**, or that procurement or audit rules were followed;
- anything about documents the bundle did not include (`MANIFEST MATCH`): they can be checked only by someone who
  holds them;
- who the reviewer is as a person. The ledger shows which key signed. Confirm separately that the reviewer key
  belongs to the reviewer you expect.

TALA does not replace LGU oversight, formal audits, procurement processes, or legal and regulatory review.

## 6. Check the keys independently

The labels "tala" and "reviewer" come from the bundle. The verifier checks that those keys were the account's
signers on the ledger, but a bundle made for a different account would carry different keys. For the end-to-end
test account the keys are:

| Role | Public key |
|---|---|
| Attestation account | `GAJL3DWX7NEAFR7SRGJVW7G7NWGQSDU6NTEXMOHPNPD3GKLUTZH6NNPH` |
| TALA | `GBHJ3WAIHL5IYTTY7PTPGVTAPBKYIT77U7E2GYJ4S7TLAZ5KW6RE3QVR` |
| Reviewer | `GC5UD7FL36Q6HAXL22X5A3J5S4FFZVFBR4O6U3IYNNA2PI3DDKU7BKIA` |

An example attestation signed by both is in the [end-to-end test log](../e2e/TEST_LOG.md); open its Stellar
Expert link to see the two signatures and the account's signers.

## 7. Limits

- **Testnet history is temporary.** Stellar Testnet is reset from time to time and its history is lost at a
  reset. Two-party bundles exported since 2026-12-18 carry a proof (the signed transaction and the signer history)
  and still verify after a reset, as `SIGNED MATCH`. Older bundles, and anything that depends on the ledger
  confirming the transaction, cannot be checked after a reset. Long-term history on mainnet is outside the current
  scope. See the [reset check](../e2e/RESET_CHECK.md).
- **Horizon history.** The signer check needs the account's full history. A Horizon server that has pruned old
  history may not have it; the verifier notes when the account's creation is missing.
- **Older bundles.** Bundles attested before two-party attestation (method `memo` or `soroban`) were signed by
  TALA alone. They give `MISMATCH` unless you pass `--allow-single-party`, which reports the commitment check and
  notes that only one party signed.

## 8. Troubleshooting

| Message | What to do |
|---|---|
| `transaction … was found` fails | Check the transaction hash, your network, and whether Testnet has been reset since the attestation. |
| `refusing to contact …` | The verifier only talks to the Horizon server it was given. Pass `--horizon=` to use another. |
| `manifest.json is in canonical form` fails | The manifest was edited, or re-saved by a tool that changed its formatting. Use the original bundle. |
| `… is not part of the attested package` | A file was added to `documents/` after export. |
