"""The study procedure against the live public API and Horizon Testnet.

Opt-in: set TALA_STUDY_LIVE=1. Reads only; it writes nothing to TALA or Stellar.
"""
import json
import os
from pathlib import Path

import pytest

import public_snapshot as ps
import verification_study as vs

pytestmark = pytest.mark.skipif(os.environ.get("TALA_STUDY_LIVE") != "1",
                                reason="set TALA_STUDY_LIVE=1 to run against talaapp.ph and Horizon Testnet")

STUDY = json.loads((Path(__file__).resolve().parents[2] / "verification" / "study.json").read_text(encoding="utf-8"))
IN_SCOPE = [p for p in STUDY["packages"] if p["status"] == "in_scope"]
PILOT = {"id": "live-test", "role": "pilot"}


@pytest.mark.parametrize("entry", IN_SCOPE, ids=lambda p: f"{p['package_code']}-{p['package_id'][:8]}")
def test_in_scope_package_matches_and_a_modification_does_not(entry):
    snapshot = ps.take_snapshot(entry["package_id"], api=STUDY["api"])
    unchanged = vs.run_attempt(snapshot, PILOT, finalized_by=entry["finalized_by"], horizon=STUDY["horizon"])
    assert unchanged["outcome"] == vs.MATCH, unchanged["exceptions"]
    assert unchanged["transaction"]["tx_hash"] == entry["tx_hash"]
    modified = vs.run_attempt(snapshot, PILOT, finalized_by=entry["finalized_by"], horizon=STUDY["horizon"],
                              modification="document_digest")
    assert modified["outcome"] == vs.MISMATCH
