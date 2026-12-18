# TALA specifications

The rules that let anyone check a TALA record without trusting TALA's servers.
Everything in this directory (documents, test vectors and the reference code)
is published under the [MIT License](LICENSE).

| Specification | Version | What it defines |
|---|---|---|
| [Evidence package canonicalization](canonicalization/v1.md) | 1.0.0 | How a package's metadata becomes the bytes that are hashed, and the SHA-256 commitment recorded on Stellar |
| [Portable evidence bundle](bundle/v1.md) | 1.0.0 | The ZIP that carries a package's files, canonical manifest, digests and Stellar reference out of TALA |
| [Two-party attestation](attestation/two-party-v1.md) | 1.0.0 (draft) | The Stellar account and transaction that need both TALA's and a reviewer's signature, and how a verifier checks both |

## Contents

| Path | What it is |
|---|---|
| [`canonicalization/vectors/v1/`](canonicalization/vectors/v1) | Test vectors: inputs, expected canonical JSON and expected commitments |
| [`reference/tala_canonical.py`](reference/tala_canonical.py) | Reference canonicalization, Python standard library only |
| [`tools/generate_vectors.py`](tools/generate_vectors.py) | Regenerates the vectors from TALA's implementation (`--check` to compare) |
| [`../backend/bundle_verify.py`](../backend/bundle_verify.py) | The bundle verifier shipped in every bundle as `verify.py` |

Check every vector with the reference implementation:

```sh
for v in spec/canonicalization/vectors/v1/*.json; do
  python spec/reference/tala_canonical.py --vector "$v"
done
```

## Versioning

Each specification has a semantic version, `MAJOR.MINOR.PATCH`.

- **PATCH:** wording, examples or extra test vectors. No implementation changes.
- **MINOR:** new optional material that does not change any existing commitment.
- **MAJOR:** any change that would give an existing package a different commitment.

A commitment that is already on Stellar can never change, so a MAJOR version
is a new document (`v2.md`) with a new payload `schema` value. Earlier
versions stay published so old packages stay verifiable.
