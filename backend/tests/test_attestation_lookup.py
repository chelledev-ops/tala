"""Reading the committed hash from a memo attestation, recorded from Horizon Testnet."""
import base64

import pytest
from stellar_sdk import Network

import attestation_lookup as al
from horizon_stub import HorizonStub
from study_fixtures import clone, horizon_tx, package

TX = package()["stellar_tx"]


def test_memo_attestation_yields_the_recorded_commitment():
    found = al.lookup(TX, server=HorizonStub({TX: horizon_tx()}))
    assert found.method == "memo"
    assert found.commitment == package()["stellar_commitment"]
    assert found.successful and found.ledger == package()["stellar_ledger"]
    assert found.notes == []
    assert found.explorer_url.endswith(TX)


def test_hash_is_normalised_before_lookup():
    stub = HorizonStub({TX: horizon_tx()})
    al.lookup(" " + TX.upper() + " ", server=stub)
    assert stub.fetched == [TX]


@pytest.mark.parametrize("bad", ["", "abc", "zz" * 32, TX + "00"])
def test_malformed_hash_is_refused_before_any_request(bad):
    stub = HorizonStub()
    with pytest.raises(al.AttestationLookupError, match="not a transaction hash"):
        al.lookup(bad, server=stub)
    assert stub.fetched == []


def test_unknown_transaction_is_a_lookup_error():
    with pytest.raises(al.AttestationLookupError, match="could not be fetched"):
        al.lookup("00" * 32, server=HorizonStub())


def test_mainnet_horizon_is_refused():
    stub = HorizonStub({TX: horizon_tx()}, passphrase=Network.PUBLIC_NETWORK_PASSPHRASE)
    with pytest.raises(al.AttestationLookupError, match="not Stellar Testnet"):
        al.lookup(TX, server=stub)


def test_an_envelope_for_another_transaction_is_refused():
    other = "11" * 32
    with pytest.raises(al.AttestationLookupError, match="is not transaction"):
        al.lookup(other, server=HorizonStub({other: horizon_tx()}))


def test_commitment_comes_from_the_signed_envelope_not_the_summary():
    tx = clone(horizon_tx())
    tx["memo"] = base64.b64encode(b"\0" * 32).decode()
    found = al.lookup(TX, server=HorizonStub({TX: tx}))
    assert found.commitment == package()["stellar_commitment"]
    assert "Horizon's memo field differs" in found.notes[0]
