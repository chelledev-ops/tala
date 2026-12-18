"""Two-party attestation transactions, offline: no Horizon calls."""
import pytest
from stellar_sdk import Account, Keypair, TransactionBuilder, TransactionEnvelope

import two_party as tp

COMMITMENT = "b964fbd2e8e1d1fb7314977b9a2074440a9dfbca5cec78d4611f4435ebf11823"
TALA = Keypair.random()
REVIEWER = Keypair.random()
OUTSIDER = Keypair.random()
ACCOUNT = Keypair.random().public_key


class _Server:
    """Just enough of stellar_sdk.Server for build_attestation."""

    def load_account(self, account_id):
        return Account(account_id, 1000)


def _prepared() -> str:
    env = tp.build_attestation(_Server(), ACCOUNT, COMMITMENT)
    return tp.sign_xdr(env.to_xdr(), TALA)


def test_the_attestation_carries_the_commitment_in_memo_and_data():
    env = tp.build_attestation(_Server(), ACCOUNT, COMMITMENT)
    assert tp.commitment_in(env) == COMMITMENT
    (op,) = env.transaction.operations
    assert op.data_name == tp.DATA_KEY
    assert op.data_value == bytes.fromhex(COMMITMENT)
    assert env.transaction.source.account_id == ACCOUNT
    assert env.signatures == []


def test_a_commitment_must_be_32_bytes():
    with pytest.raises(ValueError):
        tp.build_attestation(_Server(), ACCOUNT, "abcd")


def test_signatures_are_checked_cryptographically():
    env = TransactionEnvelope.from_xdr(_prepared(), tp.NETWORK_PASSPHRASE)
    assert tp.signed_by(env, TALA.public_key)
    assert not tp.signed_by(env, REVIEWER.public_key)


def test_both_signatures_are_accepted():
    prepared = _prepared()
    cosigned = tp.sign_xdr(prepared, REVIEWER)
    env = tp.check_cosigned(prepared, cosigned, TALA.public_key, REVIEWER.public_key)
    assert len(env.signatures) == 2


def test_the_reviewer_must_sign():
    prepared = _prepared()
    with pytest.raises(tp.CosignError, match="reviewer"):
        tp.check_cosigned(prepared, prepared, TALA.public_key, REVIEWER.public_key)


def test_a_signature_by_someone_else_is_not_the_reviewer():
    prepared = _prepared()
    with pytest.raises(tp.CosignError, match="reviewer"):
        tp.check_cosigned(prepared, tp.sign_xdr(prepared, OUTSIDER), TALA.public_key, REVIEWER.public_key)


def test_tala_must_sign():
    unsigned = tp.build_attestation(_Server(), ACCOUNT, COMMITMENT).to_xdr()
    reviewer_only = tp.sign_xdr(unsigned, REVIEWER)
    with pytest.raises(tp.CosignError, match="TALA"):
        tp.check_cosigned(unsigned, reviewer_only, TALA.public_key, REVIEWER.public_key)


def test_a_different_transaction_is_refused_even_if_signed_by_both():
    prepared = _prepared()
    other = (
        TransactionBuilder(Account(ACCOUNT, 1000), network_passphrase=tp.NETWORK_PASSPHRASE, base_fee=100)
        .append_manage_data_op(tp.DATA_KEY, bytes(32))
        .add_hash_memo(bytes(32))
        .set_timeout(60)
        .build()
    )
    other.sign(TALA)
    other.sign(REVIEWER)
    with pytest.raises(tp.CosignError, match="not the one TALA prepared"):
        tp.check_cosigned(prepared, other.to_xdr(), TALA.public_key, REVIEWER.public_key)


def test_garbage_is_not_an_envelope():
    with pytest.raises(tp.CosignError, match="not a Stellar transaction"):
        tp.check_cosigned(_prepared(), "not-xdr", TALA.public_key, REVIEWER.public_key)


def test_tala_and_the_reviewer_must_be_different_keys():
    with pytest.raises(ValueError):
        tp.configure_account(_Server(), Keypair.random(), TALA.public_key, TALA.public_key)
