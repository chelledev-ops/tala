"""Verification attempts: independence, outcomes and what each record keeps."""
import pytest

import attestation_lookup as al
import reconstruct as rc
import verification_study as vs
from horizon_stub import HorizonStub
from study_fixtures import horizon_tx, package, project_record

TX = package()["stellar_tx"]
P01 = {"id": "P01", "role": "reviewer", "did_not_finalize": True}


def _snapshot():
    return {"package": package(), "project_record": project_record(), "sources": []}


def _lookup(txs=None):
    stub = HorizonStub({TX: horizon_tx()} if txs is None else txs)
    return lambda tx_hash, horizon: al.lookup(tx_hash, server=stub)


def _run(snapshot=None, participant=P01, **kw):
    kw.setdefault("lookup", _lookup())
    return vs.run_attempt(snapshot or _snapshot(), participant, finalized_by=["F01"], **kw)


# ---- independence ----

def test_the_finalizer_cannot_verify_their_own_package():
    with pytest.raises(vs.IndependenceError, match="finalized this package"):
        _run(participant={"id": "F01", "role": "reviewer", "did_not_finalize": True})


def test_participants_must_confirm_they_did_not_finalize():
    with pytest.raises(vs.IndependenceError, match="has not confirmed"):
        _run(participant={"id": "P02", "role": "auditor"})


@pytest.mark.parametrize("pid", ["", "jane@lgu.gov.ph", "Jane Cruz"])
def test_participant_ids_are_pseudonyms(pid):
    with pytest.raises(ValueError):
        vs.check_participant({"id": pid, "role": "reviewer", "did_not_finalize": True}, [])


def test_unknown_roles_are_refused():
    with pytest.raises(ValueError, match="role"):
        vs.check_participant({"id": "P03", "role": "admin", "did_not_finalize": True}, [])


def test_pilot_runs_never_count_as_independent():
    record = _run(participant={"id": "pilot-tooling", "role": "pilot"})
    assert record["participant"]["counts_as_independent"] is False
    assert _run()["participant"]["counts_as_independent"] is True


# ---- outcomes ----

def test_unchanged_package_matches_the_testnet_attestation():
    record = _run()
    assert record["outcome"] == vs.MATCH and record["as_expected"]
    assert record["reconstruction"]["commitment"] == record["transaction"]["onchain_commitment"]
    assert record["exceptions"] == []


def test_controlled_modification_produces_the_expected_mismatch():
    record = _run(modification="document_digest")
    assert record["expected"] == vs.MISMATCH
    assert record["outcome"] == vs.MISMATCH and record["as_expected"]
    assert record["modification"]["key"] == "document_digest"


def test_reordering_control_still_matches():
    record = _run(modification="reorder_records")
    assert record["outcome"] == vs.MATCH and record["as_expected"]


def test_missing_records_are_not_reconstructable():
    snap = _snapshot()
    snap["project_record"]["evidence"].pop()
    record = _run(snap)
    assert record["outcome"] == vs.NOT_RECONSTRUCTABLE and not record["as_expected"]
    assert len(record["reconstruction"]["missing_document_ids"]) == 1
    assert "missing 1 of 4 document records" in record["exceptions"]


def test_unreachable_transaction_is_a_lookup_failure():
    record = _run(lookup=_lookup({}))
    assert record["outcome"] == vs.LOOKUP_FAILED
    assert "could not be fetched" in record["exceptions"][0]


def test_unattested_package_is_not_looked_up():
    snap = _snapshot()
    snap["package"]["stellar_tx"] = None

    def boom(*a, **k):
        raise AssertionError("looked up")
    assert _run(snap, lookup=boom)["outcome"] == vs.NOT_ATTESTED


def test_failed_transaction_is_never_a_match():
    tx = horizon_tx()
    tx["successful"] = False
    record = _run(lookup=_lookup({TX: tx}))
    assert record["outcome"] == vs.MISMATCH
    assert any("did not succeed" in e for e in record["exceptions"])


def test_ledger_and_stored_commitment_discrepancies_are_exceptions():
    snap = _snapshot()
    snap["package"]["stellar_ledger"] = 1
    snap["package"]["stellar_commitment"] = "00" * 32
    record = _run(snap)
    assert record["outcome"] == vs.MATCH
    assert any("ledger 1" in e for e in record["exceptions"])
    assert any("stored differs" in e for e in record["exceptions"])


def test_implementation_disagreement_is_reported(monkeypatch):
    real = rc.reference.commitment
    monkeypatch.setattr(rc.reference, "commitment", lambda payload: "ff" + real(payload)[2:])
    record = _run()
    assert record["reconstruction"]["implementations_agree"] is False
    assert any("disagree" in e for e in record["exceptions"])


# ---- record contents ----

def test_record_keeps_references_and_environment():
    record = _run(notes="ran on a borrowed laptop")
    assert record["format"] == vs.RECORD_FORMAT
    assert record["transaction"]["tx_hash"] == TX
    assert record["transaction"]["explorer_url"].endswith(TX)
    assert record["transaction"]["method"] == "memo"
    assert record["snapshot"]["sha256"] == vs.snapshot_digest(_snapshot())
    assert record["environment"]["stellar_sdk"]
    assert record["notes"] == "ran on a borrowed laptop"
    assert record["duration_ms"] >= 0


def test_snapshot_digest_ignores_sources_and_key_order():
    a = _snapshot()
    b = {"sources": [{"url": "x"}], "project_record": project_record(), "package": package()}
    assert vs.snapshot_digest(a) == vs.snapshot_digest(b)


# ---- storage ----

def test_attempts_round_trip_through_a_folder(tmp_path):
    a = _run()
    b = _run(modification="document_name")
    for r in (b, a):
        vs.save_attempt(r, tmp_path)
    records, rejected = vs.load_attempts(tmp_path)
    assert rejected == {}
    assert {r["attempt_id"] for r in records} == {a["attempt_id"], b["attempt_id"]}


def test_file_names_identify_the_attempt(tmp_path):
    record = _run(modification="document_digest")
    name = vs.attempt_filename(record)
    assert name.startswith(record["started_at"][:10] + "-P01-PKG-2026-002-document_digest-")


def test_broken_or_inconsistent_records_are_rejected(tmp_path):
    good = _run()
    vs.save_attempt(good, tmp_path)
    (tmp_path / "junk.json").write_text("{not json")
    forged = dict(good, attempt_id="forged", as_expected=False)
    (tmp_path / "forged.json").write_text(__import__("json").dumps(forged))
    records, rejected = vs.load_attempts(tmp_path)
    assert [r["attempt_id"] for r in records] == [good["attempt_id"]]
    assert set(rejected) == {"junk.json", "forged.json"}
    assert "as_expected does not follow" in rejected["forged.json"][0]
