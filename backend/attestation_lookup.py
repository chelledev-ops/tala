"""Read the commitment a TALA attestation put on Stellar Testnet, using the Stellar SDK.

Given the transaction hash an attestation recorded, fetch the transaction from
Horizon (stellar_sdk.Server) and decode its envelope (TransactionEnvelope) to
find the 32-byte commitment it carried:

- memo attestations: the transaction's hash memo
  (stellar_service.anchor_commitment);
- Soroban attestations: the `commitment` argument of the call to the TALA
  attestation contract's `attest` function (stellar_service.attest_on_contract).

The commitment is read from the signed envelope, not from Horizon's summary
fields, and the envelope's own hash must equal the requested transaction hash,
so a wrong or altered response cannot be mistaken for the attestation.

Unlike stellar_service.py this needs no keys or environment: anyone can run it.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field

from stellar_sdk import Address, Network, Server, TransactionEnvelope, scval
from stellar_sdk.memo import HashMemo
from stellar_sdk.operation import InvokeHostFunction, ManageData

DEFAULT_HORIZON = "https://horizon-testnet.stellar.org"
TESTNET = Network.TESTNET_NETWORK_PASSPHRASE
DATA_KEY = "isla_evidence_sha256"
EXPLORER_TX = "https://stellar.expert/explorer/testnet/tx"


class AttestationLookupError(Exception):
    """The attestation transaction could not be fetched or decoded."""


@dataclass
class OnChainAttestation:
    """What one attestation transaction recorded."""

    tx_hash: str
    successful: bool
    ledger: int | None
    created_at: str | None
    source_account: str | None
    method: str | None  # "memo" or "soroban"
    commitment: str | None  # lowercase hex, as committed on-chain
    contract_id: str | None = None
    package_id: str | None = None
    horizon_url: str = ""
    explorer_url: str = ""
    notes: list[str] = field(default_factory=list)


def _is_tx_hash(value: str) -> bool:
    return len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def decode_envelope(envelope_xdr: str, tx_hash: str) -> dict:
    """Find the commitment in a signed attestation envelope.

    Returns {"method", "commitment", "contract_id", "package_id", "notes"}.
    Raises AttestationLookupError if the envelope is not the transaction asked for.
    """
    envelope = TransactionEnvelope.from_xdr(envelope_xdr, TESTNET)
    if envelope.hash_hex() != tx_hash:
        raise AttestationLookupError("the envelope Horizon returned is not transaction " + tx_hash)
    tx = envelope.transaction
    if hasattr(tx, "inner_transaction_envelope"):  # fee bump
        tx = tx.inner_transaction_envelope.transaction

    out = {"method": None, "commitment": None, "contract_id": None, "package_id": None, "notes": []}
    for op in tx.operations:
        if isinstance(op, InvokeHostFunction) and op.host_function.invoke_contract is not None:
            call = op.host_function.invoke_contract
            if call.function_name.sc_symbol != b"attest":
                continue
            args = [scval.to_native(a) for a in call.args]
            if len(args) == 4 and isinstance(args[3], bytes) and len(args[3]) == 32:
                out.update(method="soroban", commitment=args[3].hex(), package_id=args[1],
                           contract_id=Address.from_xdr_sc_address(call.contract_address).address)
                return out

    if isinstance(tx.memo, HashMemo):
        out.update(method="memo", commitment=tx.memo.memo_hash.hex())
        data = [op for op in tx.operations if isinstance(op, ManageData) and op.data_name == DATA_KEY]
        if data and data[0].data_value != tx.memo.memo_hash:
            out["notes"].append(f"the {DATA_KEY} data entry differs from the hash memo")
        return out

    out["notes"].append("no TALA attestation (hash memo or attest call) in this transaction")
    return out


def check_network(server: Server) -> None:
    """Refuse a Horizon that is not serving Stellar Testnet."""
    root = server.root().call()
    if root.get("network_passphrase") != TESTNET:
        raise AttestationLookupError(f"Horizon serves {root.get('network_passphrase')!r}, not Stellar Testnet")


def lookup(tx_hash: str, horizon: str = DEFAULT_HORIZON, server: Server | None = None) -> OnChainAttestation:
    """Fetch an attestation transaction from Horizon and decode what it committed."""
    tx_hash = (tx_hash or "").strip().lower()
    if not _is_tx_hash(tx_hash):
        raise AttestationLookupError(f"not a transaction hash: {tx_hash!r}")
    server = server or Server(horizon_url=horizon)
    check_network(server)
    try:
        record = server.transactions().transaction(tx_hash).call()
    except Exception as exc:  # NotFoundError, ConnectionError, ...
        raise AttestationLookupError(f"transaction {tx_hash} could not be fetched ({type(exc).__name__})") from exc

    decoded = decode_envelope(record["envelope_xdr"], tx_hash)
    notes = list(decoded["notes"])
    if decoded["method"] == "memo" and record.get("memo_type") == "hash":
        if base64.b64decode(record.get("memo") or "").hex() != decoded["commitment"]:
            notes.append("Horizon's memo field differs from the memo in the signed envelope")

    return OnChainAttestation(
        tx_hash=tx_hash,
        successful=bool(record.get("successful")),
        ledger=record.get("ledger"),
        created_at=record.get("created_at"),
        source_account=record.get("source_account"),
        method=decoded["method"],
        commitment=decoded["commitment"],
        contract_id=decoded["contract_id"],
        package_id=decoded["package_id"],
        horizon_url=f"{server.horizon_url.rstrip('/')}/transactions/{tx_hash}",
        explorer_url=f"{EXPLORER_TX}/{tx_hash}",
        notes=notes,
    )
