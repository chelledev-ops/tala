"""The verifier's --online check, against Horizon responses built from real transaction envelopes.

The envelopes are built with stellar-sdk exactly as stellar_service.py builds
attestation transactions, so the byte patterns the verifier looks for are the
ones TALA really submits. No network access: Horizon is replaced by a stub.
"""
import base64

import pytest
from stellar_sdk import Account, Keypair, Network, StrKey, TransactionBuilder, scval

import bundle_verify as bv

KP = Keypair.random()
COMMITMENT = "27a697612e302843d31740c62dd88ca7cec9a749c062b15ba8abb46a9239e93f"
CONTRACT_ID = StrKey.encode_contract(bytes(range(32)))
TX_HASH = "ab" * 32


def _builder():
    return TransactionBuilder(Account(KP.public_key, 1), Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)


def _soroban_envelope(commitment=COMMITMENT, contract_id=CONTRACT_ID) -> str:
    tx = (_builder().append_invoke_contract_function_op(
        contract_id=contract_id, function_name="attest",
        parameters=[scval.to_address(KP.public_key), scval.to_string("pkg-1"),
                    scval.to_string("p1"), scval.to_bytes(bytes.fromhex(commitment))],
    ).set_timeout(180).build())
    tx.sign(KP)
    return tx.to_xdr()


def _memo_tx(commitment=COMMITMENT) -> dict:
    raw = bytes.fromhex(commitment)
    tx = (_builder().append_manage_data_op("isla_evidence_sha256", raw)
          .add_hash_memo(raw).set_timeout(180).build())
    return {"successful": True, "ledger": 123456, "memo_type": "hash",
            "memo": base64.b64encode(raw).decode(), "envelope_xdr": tx.to_xdr()}


def _stellar(method="soroban") -> dict:
    s = {"method": method, "tx_hash": TX_HASH, "ledger": 123456, "commitment": COMMITMENT,
         "package_id": "pkg-1"}
    if method == "soroban":
        s["contract_id"] = CONTRACT_ID
    return s


def _run(stellar, tx=None, error=None, commitment=COMMITMENT):
    seen = []

    def fetch(url):
        seen.append(url)
        if error:
            raise error
        return tx

    report = bv.Report()
    bv.check_stellar(stellar, commitment, report, fetch=fetch)
    return report, seen


def _failed(report):
    return [m for ok, m in report.checks if not ok]


def test_soroban_attestation_confirms():
    tx = {"successful": True, "ledger": 123456, "envelope_xdr": _soroban_envelope()}
    report, seen = _run(_stellar(), tx)
    assert report.ok, _failed(report)
    assert seen == [f"https://horizon-testnet.stellar.org/transactions/{TX_HASH}"]


def test_soroban_attestation_of_another_commitment_fails():
    tx = {"successful": True, "ledger": 123456, "envelope_xdr": _soroban_envelope("0" * 64)}
    report, _ = _run(_stellar(), tx)
    assert _failed(report) == ["the transaction passed this commitment to the attestation contract"]


def test_soroban_attestation_on_another_contract_fails():
    other = StrKey.encode_contract(bytes(32))
    tx = {"successful": True, "ledger": 123456, "envelope_xdr": _soroban_envelope(contract_id=other)}
    report, _ = _run(_stellar(), tx)
    assert _failed(report) == [f"the transaction called contract {CONTRACT_ID}"]


def test_memo_attestation_confirms():
    report, _ = _run(_stellar("memo"), _memo_tx())
    assert report.ok, _failed(report)


def test_memo_of_another_commitment_fails():
    report, _ = _run(_stellar("memo"), _memo_tx("1" * 64))
    assert _failed(report) == ["the transaction's hash memo is this commitment"]


def test_two_party_attestation_confirms_the_commitment_and_account():
    account = "G" + "A" * 55
    stellar = dict(_stellar("two_party"), account=account)
    report, _ = _run(stellar, dict(_memo_tx(), source_account=account))
    assert report.ok, _failed(report)
    assert any("standalone verifier" in n for n in report.notes)


def test_two_party_attestation_from_another_account_fails():
    stellar = dict(_stellar("two_party"), account="G" + "A" * 55)
    report, _ = _run(stellar, dict(_memo_tx(), source_account="G" + "Z" * 55))
    assert _failed(report) == ["the transaction was sent from the two-party attestation account"]


def test_failed_transaction_and_wrong_ledger_fail():
    tx = dict(_memo_tx(), successful=False, ledger=99)
    report, _ = _run(_stellar("memo"), tx)
    assert _failed(report) == ["the transaction succeeded", "the transaction is in ledger 123456"]


def test_unreachable_horizon_fails_without_raising():
    report, _ = _run(_stellar(), error=OSError("offline"))
    assert not report.ok
    assert "OSError" in _failed(report)[0]


@pytest.mark.parametrize("tx_hash", ["", "zz" * 32, "ab" * 31, "../" + "a" * 61])
def test_malformed_tx_hash_is_not_fetched(tx_hash):
    report, seen = _run(dict(_stellar(), tx_hash=tx_hash), {})
    assert seen == []
    assert _failed(report) == ["the Stellar transaction hash is well formed"]


def test_contract_hash_decodes_strkeys():
    assert bv.contract_hash(CONTRACT_ID) == bytes(range(32))
    with pytest.raises(ValueError):
        bv.contract_hash(KP.public_key)  # an account, not a contract
