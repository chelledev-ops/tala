"""Generate fixtures.json for the verifier tests (run from anywhere; needs backend/ deps).

Builds a two-party bundle with TALA's own bundle code and signs real Stellar
transactions with fixed test keys, then writes the Horizon responses a
verifier would see. Nothing is submitted to any network.

    python verifier/test/fixtures/make_fixtures.py
"""
import base64
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "backend"))
sys.path.insert(0, str(HERE.parents[2] / "backend" / "tests"))

from stellar_sdk import Account, Keypair, Network, TransactionBuilder  # noqa: E402

import bundle  # noqa: E402
import bundle_fixtures as fx  # noqa: E402
import evidence as ev  # noqa: E402

TALA = Keypair.from_raw_ed25519_seed(bytes([1] * 32))
REVIEWER = Keypair.from_raw_ed25519_seed(bytes([2] * 32))
ACCOUNT = Keypair.from_raw_ed25519_seed(bytes([3] * 32))
OTHER = Keypair.from_raw_ed25519_seed(bytes([4] * 32))
LEDGER = 5000


def toid(ledger, tx, op=0):
    return str((ledger << 32) | (tx << 12) | op)


def attestation(commitment, signers, source=ACCOUNT.public_key):
    raw = bytes.fromhex(commitment)
    tx = (TransactionBuilder(Account(source, 100), network_passphrase=Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
          .append_manage_data_op("isla_evidence_sha256", raw).add_hash_memo(raw).add_time_bounds(0, 0).build())
    for kp in signers:
        tx.sign(kp)
    return tx


def horizon_tx(tx, ledger=LEDGER, order=1, successful=True):
    return {
        "hash": tx.hash_hex(), "ledger": ledger, "successful": successful,
        "created_at": "2026-12-18T00:00:00Z", "source_account": tx.transaction.source.account_id,
        "memo_type": "hash", "memo": base64.b64encode(tx.transaction.memo.memo_hash).decode(),
        "envelope_xdr": tx.to_xdr(), "paging_token": toid(ledger, order),
    }


def op(kind, ledger, order, index, **fields):
    return {"type": kind, "paging_token": toid(ledger, order, index), "transaction_hash": f"{ledger:x}{order:x}".ljust(64, "0"),
            "created_at": f"2026-12-{10 + ledger % 7:02d}T00:00:00Z", **fields}


def two_party_setup(ledger=4000):
    a = ACCOUNT.public_key
    return [
        op("create_account", ledger - 1, 1, 1, account=a, source_account=OTHER.public_key),
        op("set_options", ledger, 1, 1, source_account=a, signer_key=TALA.public_key, signer_weight=1),
        op("set_options", ledger, 1, 2, source_account=a, signer_key=REVIEWER.public_key, signer_weight=1),
        op("set_options", ledger, 1, 3, source_account=a, master_key_weight=0, low_threshold=2, med_threshold=2, high_threshold=2),
    ]


def make_bundle(documents, files):
    """A two-party bundle for these documents, and its signed attestation."""
    import io
    import zipfile

    commitment = ev.compute_package_hash(fx.PROJECT, fx.MILESTONE, documents)[1]
    tx = attestation(commitment, [TALA, REVIEWER])
    pkg = fx.package(commitment, method="two_party")
    pkg.update({"document_ids": [d["id"] for d in documents], "stellar_tx": tx.hash_hex(), "stellar_ledger": LEDGER,
                "two_party_account": ACCOUNT.public_key,
                "two_party_signers": {"tala": TALA.public_key, "reviewer": REVIEWER.public_key},
                # What TALA records at co-sign time (two-party-v1 §6), so the bundle survives a Testnet reset.
                "two_party_proof": {"envelope_xdr": tx.to_xdr(), "signer_history": [
                    dict(o) for o in two_party_setup()],
                    "captured_at": "2026-12-18T00:00:00+00:00", "horizon": "https://horizon-testnet.stellar.org"}})
    data, _ = bundle.build_bundle(pkg, fx.PROJECT, fx.MILESTONE, documents, files, fx.USER, fx.EXPORTED_AT)
    out = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            out[name.split("/", 1)[1]] = base64.b64encode(z.read(name)).decode()
    return commitment, tx, out


def main():
    # "partial": d3 is digest-only, so the best result is MANIFEST MATCH.
    commitment, both, files = make_bundle(fx.DOCUMENTS, fx.FILES)
    # "full": every document's file is in the bundle.
    _, full_tx, full_files = make_bundle(fx.DOCUMENTS[:2], fx.FILES)
    tala_only = attestation(commitment, [TALA])
    out = {
        "keys": {"tala": TALA.public_key, "reviewer": REVIEWER.public_key, "account": ACCOUNT.public_key, "other": OTHER.public_key},
        "commitment": commitment,
        "bundle": files,
        "full_bundle": full_files,
        "transactions": {
            "both": horizon_tx(both),
            "full": horizon_tx(full_tx),
            "tala_only": horizon_tx(tala_only),
            "master_signed": horizon_tx(attestation(commitment, [ACCOUNT])),
            "tala_only_envelope": attestation(commitment, [TALA]).to_xdr(),
        },
        "operations": {
            "two_party": two_party_setup(),
            # A later rotation: the reviewer is swapped for OTHER after the attestation.
            "rotated_later": two_party_setup() + [
                op("set_options", LEDGER + 10, 1, 1, source_account=ACCOUNT.public_key, signer_key=OTHER.public_key, signer_weight=1),
                op("set_options", LEDGER + 10, 1, 2, source_account=ACCOUNT.public_key, signer_key=REVIEWER.public_key, signer_weight=0),
            ],
            # Signers added, but the master key kept weight 1 and thresholds 1: one party is enough.
            "single_party": two_party_setup()[:3] + [
                op("set_options", 4000, 1, 3, source_account=ACCOUNT.public_key, low_threshold=1, med_threshold=1, high_threshold=1),
            ],
        },
    }
    (HERE / "fixtures.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {HERE / 'fixtures.json'}")


if __name__ == "__main__":
    main()
