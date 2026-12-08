# Participant instructions

Takes about 15 minutes. You need Python 3.10 or later and internet access. You
do not need a TALA account, a wallet or any cryptocurrency.

Before you start, get your pseudonym (`P01`, `P02`, …) and your assigned
package from the study coordinator. Do not take part if you created or
attested any package in the study (the LGU Administrator account, `F01`).

## 1. Set up

```sh
git clone https://github.com/chelledev-ops/tala.git
cd tala/backend
python -m pip install -r requirements.txt
```

## 2. See the packages

```sh
python study.py packages
```

Use a package marked `in_scope`. PKG-2026-010 is used by two packages, so give
the package **id**, not the code.

## 3. Save the package's public records

Fetch them yourself, so that your attempt does not depend on anyone else's
copy:

```sh
python study.py snapshot <package id> --out my-snapshot.json
```

The output lists the URLs fetched and the SHA-256 of each response. This only
reads TALA's public pages; it changes nothing on TALA.

## 4. Verify the unchanged package

```sh
python study.py attempt --snapshot my-snapshot.json \
    --participant P04 --role reviewer --confirm-not-finalizer \
    --notes "anything you noticed"
```

Use `--role auditor` or `--role validation_participant` if that describes you
better. The command rebuilds the package, computes its SHA-256 with two
independent implementations, fetches the attestation transaction from Horizon
Testnet, and compares the hashes. Expected outcome: `MATCH`.

Optionally, open the transaction link shown and confirm the hash memo on
Stellar Expert yourself.

## 5. Verify a controlled modification

Ask the coordinator which modification to use (`python study.py
modifications` lists them), then:

```sh
python study.py attempt --snapshot my-snapshot.json \
    --participant P04 --role reviewer --confirm-not-finalizer \
    --modify document_digest
```

Expected outcome: `MISMATCH` (or `MATCH` for `reorder_records`, which is a
control).

## 6. Hand in your records

Each attempt wrote a JSON file to `verification/attempts/`. Send those files to
the coordinator, or open a pull request that adds them. Do not edit them:
`study.py report` checks that every record is consistent.

If something went wrong, such as an error, a timeout or an unexpected outcome,
keep the record anyway and describe what happened in `--notes`. Exceptions are
results too.
