# Browser walkthrough: editor and Review and Sign

[`walkthrough.mjs`](walkthrough.mjs) drives the real TALA frontend in a browser against the local pilot-mode
backend and Stellar Testnet. The recorded run is [`walkthrough.json`](walkthrough.json), with screenshots in
[`screens/`](screens).

| Step | Screenshot |
|---|---|
| The administrator creates a project and a milestone in the editor | `01` to `03` |
| Evidence is uploaded, approved and packaged (API) | |
| The administrator clicks **Sign as TALA** on the Packages page | `04`, `05` |
| The reviewer opens **Review and sign**: documents, both commitments, transaction, account | `06` |
| **Connect wallet** opens the Stellar Wallets Kit picker (Albedo, xBull, Varial/Freighter, …) | `07` |
| The reviewer's signature is added and Testnet accepts the transaction | `08` |
| The editor now locks the committed project and milestone fields; the API refuses a locked change (409) and accepts a free one | `09`, `10` |
| The exported bundle gives FULL MATCH on the ledger and SIGNED MATCH offline from its proof; TALA's verify page says VERIFIED | `11` |

**One step is not driven in the browser:** approving the transaction inside a wallet. In this run the reviewer key
in `e2e/.secrets/reviewer.env` signed the same XDR the page shows ([`reviewer_sign.py`](reviewer_sign.py)), and the
signed XDR went to the same co-sign route the page calls. Signing inside a real wallet extension is a manual step.

The walkthrough was run three times. The first two captured the wallet picker stuck on "Loading wallets…", which
was a real bug (two copies of Preact, fixed by pinning one in `frontend/package.json`); their Testnet attestations
were real but are not part of this record. The run recorded here is the third, on the fixed build.
