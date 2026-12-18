# TALA standalone verifier

Checks a TALA evidence bundle against Stellar without TALA. It recomputes the
package's commitment on your machine, following the published
[canonicalization specification](../spec/canonicalization/v1.md), and reads the
attestation transaction, its signatures and the account's signer history
straight from a public Horizon server. It never contacts TALA's website or
API, so it keeps working when they are offline or blocked.

Released under the [MIT License](LICENSE). No dependencies: Node.js 20 or
later for the command line, or any current browser for the web page.

Documentation is in progress.
