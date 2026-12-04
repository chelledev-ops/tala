# Example bundle

[`tala-bundle-PKG-EXAMPLE-001/`](tala-bundle-PKG-EXAMPLE-001) is an extracted
bundle produced by TALA's exporter from synthetic records, to show every file
described in [the bundle spec](../v1.md).

- Two documents have files (`included`); one has only its digest (`not_stored`).
- The Stellar reference is **illustrative**: the transaction hash and contract
  ID are well formed but do not exist on Testnet. The offline checks pass;
  `--online` fails, as it should for a record that is not on Stellar.

```sh
cd spec/bundle/example/tala-bundle-PKG-EXAMPLE-001
python verify.py          # Result: VERIFIED (offline)
sha256sum -c SHA256SUMS   # the same file checks without Python
```

Regenerate with `python spec/tools/generate_example_bundle.py`.
