# TALA verification study

## Requirements

- ❌ At least 10 attempts by participants who did not finalize the package: 0 independent attempts by 0 participants
- ❌ An unchanged package reproduces the hash committed on Testnet: 0 matching attempts
- ❌ A controlled modification produces a mismatch: 0 detected modifications
- ❌ Every attempt ended as expected: no independent attempts yet

## Attempts

No attempts recorded yet.

## Transaction references

—

## Exceptions

No exceptions were recorded.

## Reproducibility

—

## Pilot runs (tooling checks, not counted above)

25 runs: 11 MATCH, 11 MISMATCH, 3 NOT_RECONSTRUCTABLE. 21 ended as expected.

| # | When (UTC) | Participant | Role | Package | Modification | Expected | Outcome | Reconstructed | On-chain | Transaction |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-001 (94109fb8) | none | MATCH | MATCH | `4e9bd0cf1d14…` | `4e9bd0cf1d14…` | [`3d5bdb54df68…`](https://stellar.expert/explorer/testnet/tx/3d5bdb54df68115914d746b0bf73ed9ef9e1c3ecfe6ed5de5f89e3c3b1d6aa3b) |
| 2 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-002 (62cb44bb) | none | MATCH | MATCH | `7a3e2585f2ce…` | `7a3e2585f2ce…` | [`3c2c89ee95ca…`](https://stellar.expert/explorer/testnet/tx/3c2c89ee95ca4b735a122490ce1806cc438b09d58543ff1f1e36fa2dc3481de4) |
| 3 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-003 (47e03acd) | none | MATCH | MATCH | `0d4395f0405d…` | `0d4395f0405d…` | [`f760335db8a8…`](https://stellar.expert/explorer/testnet/tx/f760335db8a85e0ae1fe92b576ecc659c23b006d26f6220e3fd4e9ddd3fc63e7) |
| 4 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-004 (113deca5) | none | MATCH | MISMATCH ⚠ | `26886d7b5269…` | `956afcef8913…` | [`8ccbd30eff4f…`](https://stellar.expert/explorer/testnet/tx/8ccbd30eff4f442d80f4630a426b92b572e4aeb33b742596de88ac3f2247361f) |
| 5 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-008 (fe0172fb) | none | MATCH | MATCH | `5967a8276078…` | `5967a8276078…` | [`3a5efdad8059…`](https://stellar.expert/explorer/testnet/tx/3a5efdad80596305282474fab7ee177206b743c4eee5b7762830ce67cf4b895e) |
| 6 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-009 (63ecefa9) | none | MATCH | NOT_RECONSTRUCTABLE ⚠ | `—` | `eca919d3755c…` | [`3cc47c9797e8…`](https://stellar.expert/explorer/testnet/tx/3cc47c9797e81583ad5dfa227ff3002fdc00097d9813156227621b851afac592) |
| 7 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-010 (91aa4e76) | none | MATCH | NOT_RECONSTRUCTABLE ⚠ | `—` | `709b57925b60…` | [`861125fea7c2…`](https://stellar.expert/explorer/testnet/tx/861125fea7c2b3f2c6ede0fe747300af34c560f611457d70cc9bff953e343c64) |
| 8 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-010 (9526e7da) | none | MATCH | MATCH | `bb76378ce42e…` | `bb76378ce42e…` | [`02fa6facb528…`](https://stellar.expert/explorer/testnet/tx/02fa6facb5283af17f96d08f9f3880d46679bf17e53fb9ebc9ae34c3b5538559) |
| 9 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-011 (3e24889a) | none | MATCH | NOT_RECONSTRUCTABLE ⚠ | `—` | `93d20a535b18…` | [`61089457eff1…`](https://stellar.expert/explorer/testnet/tx/61089457eff1d39f626244a829c9426276ebe40beec7b98aca848f221090df18) |
| 10 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-001 (94109fb8) | document_digest | MISMATCH | MISMATCH | `1121bdb7e114…` | `4e9bd0cf1d14…` | [`3d5bdb54df68…`](https://stellar.expert/explorer/testnet/tx/3d5bdb54df68115914d746b0bf73ed9ef9e1c3ecfe6ed5de5f89e3c3b1d6aa3b) |
| 11 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-002 (62cb44bb) | document_digest | MISMATCH | MISMATCH | `acfb8aa30372…` | `7a3e2585f2ce…` | [`3c2c89ee95ca…`](https://stellar.expert/explorer/testnet/tx/3c2c89ee95ca4b735a122490ce1806cc438b09d58543ff1f1e36fa2dc3481de4) |
| 12 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-003 (47e03acd) | document_digest | MISMATCH | MISMATCH | `ccdacae1968d…` | `0d4395f0405d…` | [`f760335db8a8…`](https://stellar.expert/explorer/testnet/tx/f760335db8a85e0ae1fe92b576ecc659c23b006d26f6220e3fd4e9ddd3fc63e7) |
| 13 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-008 (fe0172fb) | document_digest | MISMATCH | MISMATCH | `1a37deb8475f…` | `5967a8276078…` | [`3a5efdad8059…`](https://stellar.expert/explorer/testnet/tx/3a5efdad80596305282474fab7ee177206b743c4eee5b7762830ce67cf4b895e) |
| 14 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-010 (9526e7da) | document_digest | MISMATCH | MISMATCH | `4a8b3f524f6c…` | `bb76378ce42e…` | [`02fa6facb528…`](https://stellar.expert/explorer/testnet/tx/02fa6facb5283af17f96d08f9f3880d46679bf17e53fb9ebc9ae34c3b5538559) |
| 15 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-001 (94109fb8) | document_name | MISMATCH | MISMATCH | `54492069879d…` | `4e9bd0cf1d14…` | [`3d5bdb54df68…`](https://stellar.expert/explorer/testnet/tx/3d5bdb54df68115914d746b0bf73ed9ef9e1c3ecfe6ed5de5f89e3c3b1d6aa3b) |
| 16 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-001 (94109fb8) | document_status | MISMATCH | MISMATCH | `bfd8e73c8cf7…` | `4e9bd0cf1d14…` | [`3d5bdb54df68…`](https://stellar.expert/explorer/testnet/tx/3d5bdb54df68115914d746b0bf73ed9ef9e1c3ecfe6ed5de5f89e3c3b1d6aa3b) |
| 17 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-001 (94109fb8) | document_date | MISMATCH | MISMATCH | `8d661485ad8d…` | `4e9bd0cf1d14…` | [`3d5bdb54df68…`](https://stellar.expert/explorer/testnet/tx/3d5bdb54df68115914d746b0bf73ed9ef9e1c3ecfe6ed5de5f89e3c3b1d6aa3b) |
| 18 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-001 (94109fb8) | project_name | MISMATCH | MISMATCH | `48f66130eb59…` | `4e9bd0cf1d14…` | [`3d5bdb54df68…`](https://stellar.expert/explorer/testnet/tx/3d5bdb54df68115914d746b0bf73ed9ef9e1c3ecfe6ed5de5f89e3c3b1d6aa3b) |
| 19 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-001 (94109fb8) | drop_document | MISMATCH | MISMATCH | `79dec6ec2cd3…` | `4e9bd0cf1d14…` | [`3d5bdb54df68…`](https://stellar.expert/explorer/testnet/tx/3d5bdb54df68115914d746b0bf73ed9ef9e1c3ecfe6ed5de5f89e3c3b1d6aa3b) |
| 20 | 2026-12-08 06:26 | pilot-tooling | pilot | PKG-2026-001 (94109fb8) | reorder_records | MATCH | MATCH | `4e9bd0cf1d14…` | `4e9bd0cf1d14…` | [`3d5bdb54df68…`](https://stellar.expert/explorer/testnet/tx/3d5bdb54df68115914d746b0bf73ed9ef9e1c3ecfe6ed5de5f89e3c3b1d6aa3b) |
| 21 | 2026-12-08 06:28 | pilot-tooling | pilot | PKG-2026-001 (94109fb8) | none | MATCH | MATCH | `4e9bd0cf1d14…` | `4e9bd0cf1d14…` | [`3d5bdb54df68…`](https://stellar.expert/explorer/testnet/tx/3d5bdb54df68115914d746b0bf73ed9ef9e1c3ecfe6ed5de5f89e3c3b1d6aa3b) |
| 22 | 2026-12-08 06:28 | pilot-tooling | pilot | PKG-2026-002 (62cb44bb) | none | MATCH | MATCH | `7a3e2585f2ce…` | `7a3e2585f2ce…` | [`3c2c89ee95ca…`](https://stellar.expert/explorer/testnet/tx/3c2c89ee95ca4b735a122490ce1806cc438b09d58543ff1f1e36fa2dc3481de4) |
| 23 | 2026-12-08 06:28 | pilot-tooling | pilot | PKG-2026-003 (47e03acd) | none | MATCH | MATCH | `0d4395f0405d…` | `0d4395f0405d…` | [`f760335db8a8…`](https://stellar.expert/explorer/testnet/tx/f760335db8a85e0ae1fe92b576ecc659c23b006d26f6220e3fd4e9ddd3fc63e7) |
| 24 | 2026-12-08 06:28 | pilot-tooling | pilot | PKG-2026-008 (fe0172fb) | none | MATCH | MATCH | `5967a8276078…` | `5967a8276078…` | [`3a5efdad8059…`](https://stellar.expert/explorer/testnet/tx/3a5efdad80596305282474fab7ee177206b743c4eee5b7762830ce67cf4b895e) |
| 25 | 2026-12-08 06:28 | pilot-tooling | pilot | PKG-2026-010 (9526e7da) | none | MATCH | MATCH | `bb76378ce42e…` | `bb76378ce42e…` | [`02fa6facb528…`](https://stellar.expert/explorer/testnet/tx/02fa6facb5283af17f96d08f9f3880d46679bf17e53fb9ebc9ae34c3b5538559) |

### Pilot reproducibility

| Package | Modification | Attempts | Participants | Distinct hashes | Distinct snapshots | Environments | Implementations agree | Reproduced |
|---|---|---|---|---|---|---|---|---|
| PKG-2026-001 (94109fb8) | document_date | 1 | 1 | 1 | 1 | 1 | 1/1 | yes |
| PKG-2026-001 (94109fb8) | document_digest | 1 | 1 | 1 | 1 | 1 | 1/1 | yes |
| PKG-2026-001 (94109fb8) | document_name | 1 | 1 | 1 | 1 | 1 | 1/1 | yes |
| PKG-2026-001 (94109fb8) | document_status | 1 | 1 | 1 | 1 | 1 | 1/1 | yes |
| PKG-2026-001 (94109fb8) | drop_document | 1 | 1 | 1 | 1 | 1 | 1/1 | yes |
| PKG-2026-001 (94109fb8) | none | 2 | 1 | 1 | 1 | 1 | 2/2 | yes |
| PKG-2026-001 (94109fb8) | project_name | 1 | 1 | 1 | 1 | 1 | 1/1 | yes |
| PKG-2026-001 (94109fb8) | reorder_records | 1 | 1 | 1 | 1 | 1 | 1/1 | yes |
| PKG-2026-002 (62cb44bb) | document_digest | 1 | 1 | 1 | 1 | 1 | 1/1 | yes |
| PKG-2026-002 (62cb44bb) | none | 2 | 1 | 1 | 1 | 1 | 2/2 | yes |
| PKG-2026-003 (47e03acd) | document_digest | 1 | 1 | 1 | 1 | 1 | 1/1 | yes |
| PKG-2026-003 (47e03acd) | none | 2 | 1 | 1 | 1 | 1 | 2/2 | yes |
| PKG-2026-004 (113deca5) | none | 1 | 1 | 1 | 1 | 1 | 1/1 | yes |
| PKG-2026-008 (fe0172fb) | document_digest | 1 | 1 | 1 | 1 | 1 | 1/1 | yes |
| PKG-2026-008 (fe0172fb) | none | 2 | 1 | 1 | 1 | 1 | 2/2 | yes |
| PKG-2026-009 (63ecefa9) | none | 1 | 1 | 1 | 1 | 1 | 0/1 | n/a (not rebuilt) |
| PKG-2026-010 (9526e7da) | document_digest | 1 | 1 | 1 | 1 | 1 | 1/1 | yes |
| PKG-2026-010 (91aa4e76) | none | 1 | 1 | 1 | 1 | 1 | 0/1 | n/a (not rebuilt) |
| PKG-2026-010 (9526e7da) | none | 2 | 1 | 1 | 1 | 1 | 2/2 | yes |
| PKG-2026-011 (3e24889a) | none | 1 | 1 | 1 | 1 | 1 | 0/1 | n/a (not rebuilt) |

Environments used: Windows / Python 3.14.0 / stellar-sdk 12.2.0.
Attempt duration: median 1477 ms, longest 2351 ms.

### Pilot exceptions

- missing 2 of 3 document records (attempts #6)
- missing 3 of 4 document records (attempts #7)
- missing 4 of 5 document records (attempts #9)
