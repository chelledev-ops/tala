"""study.py end to end, with Horizon and the public API stubbed."""
import json

import pytest

import attestation_lookup as al
import public_snapshot as ps
import study
from horizon_stub import HorizonStub
from study_fixtures import horizon_tx, package, project_record

TX = package()["stellar_tx"]


@pytest.fixture()
def env(tmp_path, monkeypatch):
    stub = HorizonStub({TX: horizon_tx()})
    real_lookup = al.lookup
    monkeypatch.setattr(al, "lookup", lambda h, horizon=al.DEFAULT_HORIZON, server=None: real_lookup(h, server=stub))
    snap = tmp_path / "snap.json"
    ps.save({"snapshot_format": "tala.study-snapshot.v1", "package": package(),
             "project_record": project_record(), "sources": []}, snap)
    plan = tmp_path / "study.json"
    plan.write_text(json.dumps({"packages": [{"package_id": package()["id"], "package_code": "PKG-2026-002",
                                              "tx_hash": TX, "finalized_by": ["F01"]}]}))
    return tmp_path, snap, plan


def _attempt(env, *extra):
    tmp, snap, plan = env
    return study.main(["--study", str(plan), "attempt", "--snapshot", str(snap), "--out", str(tmp / "attempts"),
                       *extra])


def test_unchanged_attempt_matches_and_is_recorded(env, capsys):
    assert _attempt(env, "--participant", "P01", "--role", "reviewer", "--confirm-not-finalizer") == 0
    out = capsys.readouterr().out
    assert "Outcome         MATCH (expected MATCH)" in out
    files = list((env[0] / "attempts").glob("*.json"))
    assert len(files) == 1 and json.loads(files[0].read_text(encoding="utf-8"))["outcome"] == "MATCH"


def test_controlled_modification_attempt_reports_mismatch(env, capsys):
    assert _attempt(env, "--participant", "P02", "--role", "auditor", "--confirm-not-finalizer",
                    "--modify", "document_name") == 0
    assert "Outcome         MISMATCH (expected MISMATCH)" in capsys.readouterr().out


def test_finalizer_from_the_study_plan_is_refused(env, capsys):
    assert _attempt(env, "--participant", "F01", "--role", "reviewer", "--confirm-not-finalizer") == 1
    assert "finalized this package" in capsys.readouterr().err
    assert not (env[0] / "attempts").exists()


def test_attempt_without_confirmation_is_refused(env, capsys):
    assert _attempt(env, "--participant", "P03", "--role", "reviewer") == 1
    assert "has not confirmed" in capsys.readouterr().err


def test_report_counts_recorded_attempts(env, capsys):
    tmp = env[0]
    _attempt(env, "--participant", "P01", "--role", "reviewer", "--confirm-not-finalizer")
    _attempt(env, "--participant", "P02", "--role", "auditor", "--confirm-not-finalizer", "--modify", "document_digest")
    capsys.readouterr()
    out = tmp / "REPORT.md"
    assert study.main(["report", "--attempts", str(tmp / "attempts"), "--pilot", str(tmp / "none"),
                       "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "2 independent attempts by 2 participants (P01, P02)" in text
    assert "✅ A controlled modification produces a mismatch" in text


def test_packages_lists_the_plan(env, capsys):
    assert study.main(["--study", str(env[2]), "packages"]) == 0
    out = capsys.readouterr().out
    assert "PKG-2026-002" in out and "finalized by F01" in out


def test_bad_usage_exits_2():
    with pytest.raises(SystemExit) as exc:
        study.main(["attempt"])
    assert exc.value.code == 2
