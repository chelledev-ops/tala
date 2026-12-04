TALA evidence bundle: PKG-EXAMPLE-001

This folder holds an evidence package exported from TALA, with everything
needed to check it without TALA's servers:

  manifest.json  the canonical manifest; its SHA-256 is the package's commitment
  bundle.json    package details, document digests and the Stellar reference
  documents/     the evidence files that were available for export
  SHA256SUMS     the SHA-256 of every file above
  verify.py      a verifier that needs only Python 3.9 or later

To check it:

  python verify.py            offline checks
  python verify.py --online   also confirm the commitment on Stellar Testnet

or, without Python: sha256sum -c SHA256SUMS, then compare the SHA-256 of
manifest.json with the commitment recorded on Stellar.

Commitment (SHA-256 of manifest.json): b964fbd2e8e1d1fb7314977b9a2074440a9dfbca5cec78d4611f4435ebf11823
Stellar Testnet transaction: 0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e
  https://stellar.expert/explorer/testnet/tx/0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e0e
Attestation contract: CAAQCAIBAEAQCAIBAEAQCAIBAEAQCAIBAEAQCAIBAEAQCAIBAEAQC526

A match shows the package is unchanged since it was attested. It does not show
that the information in it is true, complete or legally sufficient.

The documents may contain sensitive information. Share this bundle only with
people who are authorized to see them.

Format: spec/bundle/v1.md and spec/canonicalization/v1.md at
https://github.com/chelledev-ops/tala (MIT License).
