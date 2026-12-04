# TALA specifications

The rules that let anyone check a TALA record without trusting TALA's servers.
Everything in this directory (documents, test vectors and the reference code)
is published under the [MIT License](LICENSE).

| Specification | Version | What it defines |
|---|---|---|
| [Evidence package canonicalization](canonicalization/v1.md) | 1.0.0 | How a package's metadata becomes the bytes that are hashed, and the SHA-256 commitment recorded on Stellar |

## Versioning

Each specification has a semantic version, `MAJOR.MINOR.PATCH`.

- **PATCH:** wording, examples or extra test vectors. No implementation changes.
- **MINOR:** new optional material that does not change any existing commitment.
- **MAJOR:** any change that would give an existing package a different commitment.

A commitment that is already on Stellar can never change, so a MAJOR version
is a new document (`v2.md`) with a new payload `schema` value. Earlier
versions stay published so old packages stay verifiable.
