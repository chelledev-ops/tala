"""Reading the committed hash from a Soroban attest() call, built as stellar_service.py builds it."""
from stellar_sdk import Account, Keypair, Network, StrKey, TransactionBuilder, scval

import attestation_lookup as al
from horizon_stub import HorizonStub

KP = Keypair.random()
CONTRACT = StrKey.encode_contract(bytes(range(32)))
COMMITMENT = "27a697612e302843d31740c62dd88ca7cec9a749c062b15ba8abb46a9239e93f"


def _record(function="attest", commitment=COMMITMENT, memo=None):
    builder = TransactionBuilder(Account(KP.public_key, 1), Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
    builder.append_invoke_contract_function_op(
        contract_id=CONTRACT, function_name=function,
        parameters=[scval.to_address(KP.public_key), scval.to_string("pkg-1"),
                    scval.to_string("project-1"), scval.to_bytes(bytes.fromhex(commitment))])
    if memo:
        builder.add_hash_memo(bytes.fromhex(memo))
    tx = builder.set_timeout(180).build()
    tx.sign(KP)
    return tx.hash_hex(), {"successful": True, "ledger": 777, "source_account": KP.public_key,
                           "envelope_xdr": tx.to_xdr(), "memo_type": "hash" if memo else "none"}


def test_attest_call_yields_its_commitment_contract_and_package():
    tx_hash, record = _record()
    found = al.lookup(tx_hash, server=HorizonStub({tx_hash: record}))
    assert (found.method, found.commitment) == ("soroban", COMMITMENT)
    assert found.contract_id == CONTRACT
    assert found.package_id == "pkg-1"


def test_other_contract_functions_are_not_attestations():
    tx_hash, record = _record(function="get")
    found = al.lookup(tx_hash, server=HorizonStub({tx_hash: record}))
    assert found.commitment is None
    assert "no TALA attestation" in found.notes[0]


def test_attest_call_wins_over_an_unrelated_memo():
    tx_hash, record = _record(memo="00" * 32)
    found = al.lookup(tx_hash, server=HorizonStub({tx_hash: record}))
    assert (found.method, found.commitment) == ("soroban", COMMITMENT)


def test_memo_data_entry_disagreeing_with_the_memo_is_noted():
    builder = TransactionBuilder(Account(KP.public_key, 1), Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
    tx = (builder.append_manage_data_op(al.DATA_KEY, bytes(32))
          .add_hash_memo(bytes.fromhex(COMMITMENT)).set_timeout(180).build())
    found = al.decode_envelope(tx.to_xdr(), tx.hash_hex())
    assert found["commitment"] == COMMITMENT
    assert "data entry differs" in found["notes"][0]
