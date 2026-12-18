# TALA two-party attestation

**Version 1.1.0** · Status: draft · License: [MIT](../LICENSE)

A two-party attestation records a package's commitment from a Stellar account
that neither TALA nor the reviewer can use alone. Every attestation needs both
signatures, so TALA cannot record, replace or back-date a commitment on its
own, and neither can the reviewer.

The key words MUST, MUST NOT, SHOULD and MAY are used as described in RFC 2119.

## 1. The attestation account

A Stellar Testnet account configured with `setOptions`:

| Setting | Value |
|---|---|
| Master key weight | `0` (the account's own key can sign nothing) |
| TALA signer | TALA's attestation public key, weight `1` |
| Reviewer signer | The independent reviewer's public key, weight `1` |
| Low, medium and high thresholds | `2`, `2`, `2` |

With these values every operation, including a later `setOptions` that would
change the signers or thresholds, needs both signatures. Neither party can
rotate the other out alone.

TALA holds its secret key on its server. The reviewer holds theirs in their
own wallet. Neither key is ever sent to the other party.

## 2. The attestation transaction

| Field | Value |
|---|---|
| Source account | The attestation account |
| Memo | Type `hash`, the 32 commitment bytes |
| Operation | One `manage_data`, name `isla_evidence_sha256`, value the 32 commitment bytes |
| Signatures | One by TALA's key and one by the reviewer's key, over the transaction hash |

The commitment is the one defined by
[canonicalization v1 §4](../canonicalization/v1.md#4-commitment).
The transaction carries no document contents and no personal data.

The flow:

1. TALA computes the commitment, builds the transaction and signs it.
2. The reviewer checks the package, then adds their signature in their own
   wallet. Any wallet that signs Stellar transaction XDR can do this.
3. The transaction is submitted. The network accepts it only if the
   signatures meet the account's thresholds at that moment. A transaction
   signed by one party fails with `tx_bad_auth`.

## 3. In a bundle

A bundle ([bundle v1](../bundle/v1.md)) for a two-party attestation has
`stellar.method` `two_party` and these keys:

| Key | Meaning |
|---|---|
| `account` | The attestation account (`G…`) |
| `signers` | `{"tala": "G…", "reviewer": "G…"}`, the keys expected to sign |
| `memo_type` | Always `hash` |
| `proof` | Optional: the signed envelope and signer history (§6) |

The names in `signers` are labels only. A verifier MUST check the keys
against the account's signers on the ledger (§4), never trust them because the
bundle says so.

## 4. Verifying

A verifier reads everything from a public Horizon server:

1. **Transaction.** Fetch `/transactions/{tx_hash}`. It MUST have succeeded,
   its source MUST be the attestation account, its hash memo MUST be the
   commitment, and its `manage_data` value MUST be the commitment.
2. **Signatures.** Decode the signed envelope. Recompute the transaction hash
   as `SHA-256(network_id ‖ ENVELOPE_TYPE_TX ‖ transaction XDR)`, where
   `network_id` is the SHA-256 of the network passphrase, and check that it
   equals the hash Horizon reports. Verify every signature with Ed25519
   against that hash and the signer keys.
3. **Signer set at that ledger.** Rebuild the account's signers and
   thresholds as they were just before the transaction, from the account's
   `create_account` and `set_options` operations on Horizon, in ledger order.
   The account's current signers MUST NOT be used instead: a later rotation
   does not change the result for an earlier attestation.
4. **Both parties.** Every signer with a weight above zero at that time MUST
   have a valid signature, the valid signatures' weights MUST reach the
   medium threshold, and the two keys in `signers` MUST be exactly those
   signers.

## 5. Results

| Result | Meaning |
|---|---|
| `FULL MATCH` | Every document in the manifest is present and matches its digest, the manifest's SHA-256 equals the commitment on Stellar, and both required signatures are valid. |
| `MANIFEST MATCH` | As `FULL MATCH`, but one or more document files were not provided. Those documents are reported as "hash recorded, file not checked". This shows the manifest was co-signed; it does not show that the missing files are unchanged. |
| `MISMATCH` | A provided file differs from its digest, the commitment differs from Stellar, a signature is invalid, or the required signers did not both sign. |
| `NOT ATTESTED` | The bundle names no Stellar transaction. |
| `SIGNED MATCH` | Horizon has no record of the transaction (for example after a Testnet reset), but the bundle's proof (§6) shows both keys signed a transaction carrying this commitment. |

Each document is reported as `verified`, `not provided` or `mismatch`.

A match shows that the bundle is the one both signers recorded on Stellar. It
does not show that the information in it is true, complete or legally
sufficient, or that an LGU approved the project.

## 6. History and Testnet resets

Verification on the ledger needs Horizon's history for the transaction and for
the account's signer changes. Stellar Testnet is reset from time to time and
its history is lost at a reset.

So that a bundle stays checkable after a reset, TALA records two things when
the attestation is accepted, and the bundle carries them as `stellar.proof`:

| Key | Meaning |
|---|---|
| `envelope_xdr` | The signed transaction envelope, base64 |
| `signer_history` | The account's `create_account` and `set_options` operations before the transaction, as Horizon reported them |
| `captured_at`, `horizon` | When and from which Horizon server the history was read |

When Horizon has no record of the transaction, a verifier MAY check the proof
instead:

1. The envelope hashes to `stellar.tx_hash` (§4 step 2), its source is the
   attestation account, and its hash memo and `manage_data` value are the
   commitment.
2. The signer set is rebuilt from `signer_history` (§4 step 3), and both
   signatures are verified against it (§4 step 4).

The result is `SIGNED MATCH`: both keys signed a transaction carrying this
commitment, under the signer set the history records. It is weaker than a
match on the ledger: it does not show that the network accepted the
transaction, and the signer history is TALA's record of the ledger, not the
ledger itself. Check the two keys independently. Long-term history on mainnet
is outside this version.

## 7. Changes

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-18 | First version. |
| 1.1.0 | 2026-12-18 | The bundle proof and `SIGNED MATCH`, for checking after a Testnet reset. |
