"""The study report tallies requirements and shows every attempt's evidence."""
import attestation_lookup as al
import study_report as sr
import verification_study as vs
from horizon_stub import HorizonStub
from study_fixtures import horizon_tx, package, project_record

TX = package()["stellar_tx"]


def _attempt(pid="P01", role="reviewer", modification=None):
    stub = HorizonStub({TX: horizon_tx()})
    return vs.run_attempt({"package": package(), "project_record": project_record()},
                          {"id": pid, "role": role, "did_not_finalize": True}, finalized_by=["F01"],
                          modification=modification, lookup=lambda h, horizon: al.lookup(h, server=stub))


def test_ten_independent_attempts_with_a_match_and_a_mismatch_meet_the_requirements():
    records = [_attempt(f"P{i:02d}") for i in range(1, 10)] + [_attempt("P10", modification="document_digest")]
    assert all(met for _, met, _ in sr.requirements(records))


def test_nine_attempts_are_not_enough():
    records = [_attempt(f"P{i:02d}") for i in range(1, 9)] + [_attempt("P09", modification="document_name")]
    results = sr.requirements(records)
    assert results[0][1] is False and "9 independent attempts" in results[0][2]


def test_pilot_runs_do_not_count():
    records = [_attempt("pilot", role="pilot") for _ in range(12)]
    assert sr.requirements(records)[0][1] is False
    assert "0 independent attempts" in sr.requirements(records)[0][2]


def test_unchanged_match_and_controlled_mismatch_are_both_required():
    only_matches = [_attempt(f"P{i:02d}") for i in range(10)]
    assert [met for _, met, _ in sr.requirements(only_matches)] == [True, True, False, True]


def test_report_lists_attempts_transactions_and_reproducibility():
    records = [_attempt("P01"), _attempt("P02"), _attempt("P03", modification="document_digest")]
    text = sr.render(records)
    assert "| 3 |" in text and "document_digest" in text
    assert f"`{TX}`" in text and "stellar.expert/explorer/testnet/tx/" + TX in text
    assert "No exceptions were recorded." in text
    # Two unchanged attempts gave one hash: reproduced.
    assert f"| PKG-2026-002 ({package()['id'][:8]}) | none | 2 | 2 | 1 |" in text


def test_report_groups_exceptions_and_flags_unexpected_outcomes():
    a = _attempt()
    a["exceptions"] = ["Horizon was slow"]
    b = _attempt("P02")
    b["exceptions"] = ["Horizon was slow"]
    b["outcome"], b["as_expected"] = vs.MISMATCH, False
    text = sr.render([a, b])
    assert "- Horizon was slow (attempts #1, #2)" in text
    assert "MISMATCH ⚠" in text


def test_report_shows_pilot_and_rejected_sections_separately():
    text = sr.render([], rejected={"bad.json": ["missing outcome"]}, pilot=[_attempt("pilot", role="pilot")])
    assert "No attempts recorded yet." in text
    assert "## Pilot runs" in text
    assert "1 runs: 1 MATCH. 1 ended as expected." in text
    assert "- `bad.json`: missing outcome" in text


def test_packages_that_could_not_be_rebuilt_are_not_called_reproduced():
    a = _attempt()
    a["reconstruction"]["commitment"] = None
    assert "n/a (not rebuilt)" in sr.render([a])
