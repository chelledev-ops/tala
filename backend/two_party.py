"""Two-party attestation on Stellar Testnet (spec/attestation/two-party-v1.md).

The commitment is recorded from an account whose master key has weight 0 and
whose two signers, TALA and an independent reviewer, have weight 1 each, with
every threshold at 2. The network accepts an attestation only when both have
signed it, so neither party can record or replace a commitment alone.

TALA builds the transaction and signs it with its server-side key; the
reviewer adds a signature in their own wallet. This module never sees the
reviewer's secret key except in `configure_account`, which a tester runs once
on their own machine to set the account up.

Nothing here reads TALA's database or environment at import time, so the
functions are easy to test offline.
"""
from __future__ import annotations

import hashlib

from stellar_sdk import (Keypair, Network, Server, TransactionBuilder,
                         TransactionEnvelope)
from stellar_sdk.exceptions import BadRequestError

NETWORK_PASSPHRASE = Network.TESTNET_NETWORK_PASSPHRASE
DATA_KEY = "isla_evidence_sha256"
METHOD = "two_party"
THRESHOLD = 2
SIGNER_WEIGHT = 1
# How long the reviewer has to add their signature before the transaction expires.
COSIGN_WINDOW_SECONDS = 3600


class CosignError(ValueError):
    """A co-signed transaction is not the one TALA prepared, or lacks a signature."""


def _check_commitment(commitment: str) -> bytes:
    raw = bytes.fromhex(commitment.lower())
    if len(raw) != 32:
        raise ValueError("a commitment is 32 bytes (64 hex characters)")
    return raw


def configure_account(server: Server, account_kp: Keypair, tala_public: str, reviewer_public: str):
    """Make `account_kp`'s account two-party: both signers weight 1, master 0, thresholds 2.

    One transaction, signed by the account's master key, which loses all its
    weight as the transaction applies. Returns Horizon's response.
    """
    if tala_public == reviewer_public:
        raise ValueError("TALA and the reviewer must be different keys")
    source = server.load_account(account_kp.public_key)
    tx = (
        TransactionBuilder(source, network_passphrase=NETWORK_PASSPHRASE, base_fee=100)
        .append_ed25519_public_key_signer(tala_public, SIGNER_WEIGHT)
        .append_ed25519_public_key_signer(reviewer_public, SIGNER_WEIGHT)
        .append_set_options_op(master_weight=0, low_threshold=THRESHOLD,
                               med_threshold=THRESHOLD, high_threshold=THRESHOLD)
        .set_timeout(180)
        .build()
    )
    tx.sign(account_kp)
    return server.submit_transaction(tx)


def account_signers(server: Server, account: str) -> dict:
    """The account's current signers and thresholds, as Horizon reports them."""
    data = server.accounts().account_id(account).call()
    return {
        "signers": {s["key"]: s["weight"] for s in data["signers"]},
        "thresholds": data["thresholds"],
    }


def build_attestation(server: Server, account: str, commitment: str,
                      timeout: int = COSIGN_WINDOW_SECONDS) -> TransactionEnvelope:
    """The unsigned attestation transaction: a hash memo and a manage_data entry."""
    raw = _check_commitment(commitment)
    source = server.load_account(account)
    return (
        TransactionBuilder(source, network_passphrase=NETWORK_PASSPHRASE, base_fee=100)
        .append_manage_data_op(DATA_KEY, raw)
        .add_hash_memo(raw)
        .set_timeout(timeout)
        .build()
    )


def sign_xdr(xdr: str, keypair: Keypair) -> str:
    """Add `keypair`'s signature to a transaction envelope and return the new XDR."""
    env = TransactionEnvelope.from_xdr(xdr, NETWORK_PASSPHRASE)
    env.sign(keypair)
    return env.to_xdr()


def signed_by(env: TransactionEnvelope, public_key: str) -> bool:
    """Whether the envelope carries a valid signature by `public_key` over its hash."""
    kp = Keypair.from_public_key(public_key)
    tx_hash = env.hash()
    for sig in env.signatures:
        if sig.signature_hint != kp.signature_hint():
            continue
        try:
            kp.verify(tx_hash, sig.signature)
            return True
        except Exception:  # BadSignatureError
            continue
    return False


def commitment_in(env: TransactionEnvelope) -> str | None:
    """The commitment a two-party attestation carries in its hash memo, or None."""
    memo = env.transaction.memo
    value = getattr(memo, "memo_hash", None)
    return value.hex() if value else None


def check_cosigned(prepared_xdr: str, cosigned_xdr: str, tala_public: str, reviewer_public: str) -> TransactionEnvelope:
    """Accept the reviewer's XDR only if it is the prepared transaction, signed by both.

    The reviewer's wallet returns the whole envelope, so check that nothing
    but the signatures changed: same transaction hash, both signatures valid.
    """
    prepared = TransactionEnvelope.from_xdr(prepared_xdr, NETWORK_PASSPHRASE)
    try:
        cosigned = TransactionEnvelope.from_xdr(cosigned_xdr, NETWORK_PASSPHRASE)
    except Exception as exc:
        raise CosignError(f"not a Stellar transaction envelope ({type(exc).__name__})") from exc
    if cosigned.hash() != prepared.hash():
        raise CosignError("the signed transaction is not the one TALA prepared")
    if not signed_by(cosigned, tala_public):
        raise CosignError("TALA's signature is missing or invalid")
    if not signed_by(cosigned, reviewer_public):
        raise CosignError("the reviewer's signature is missing or invalid")
    return cosigned


def submit(server: Server, env: TransactionEnvelope) -> dict:
    """Submit a signed attestation. Returns Horizon's response; raises BadRequestError on rejection."""
    return server.submit_transaction(env)


SIGNER_FIELDS = ("type", "paging_token", "transaction_hash", "created_at", "source_account", "account",
                 "master_key_weight", "low_threshold", "med_threshold", "high_threshold", "signer_key", "signer_weight")


def signer_history(server: Server, account: str, tx_hash: str) -> list[dict]:
    """The account's create_account and set_options operations before the transaction, from Horizon.

    Stored with the attestation and shipped in the bundle, so the signatures can
    still be checked against the signer set after a Testnet reset erases the
    ledger history (spec/attestation/two-party-v1.md §6).
    """
    token = int(server.transactions().transaction(tx_hash).call()["paging_token"])
    out, cursor = [], None
    for _ in range(50):
        call = server.operations().for_account(account).order(desc=False).limit(200)
        if cursor:
            call = call.cursor(cursor)
        records = call.call()["_embedded"]["records"]
        if not records:
            break
        for op in records:
            if int(op["paging_token"]) >= token:
                return out
            if op["type"] == "create_account" and op.get("account") == account or \
                    op["type"] == "set_options" and op.get("source_account") == account:
                out.append({k: op[k] for k in SIGNER_FIELDS if k in op})
        cursor = records[-1]["paging_token"]
    return out


def rejection_codes(exc: BadRequestError) -> dict:
    """The result codes Horizon gave for a rejected transaction, e.g. {'transaction': 'tx_bad_auth'}."""
    extras = (getattr(exc, "extras", None) or {}) or {}
    return dict(extras.get("result_codes") or {})


def tx_hash_hex(env: TransactionEnvelope) -> str:
    return env.hash_hex()


def network_id() -> bytes:
    return hashlib.sha256(NETWORK_PASSPHRASE.encode()).digest()
