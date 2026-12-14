"""A reviewer's decision is Approved or Rejected, nothing else."""
import pytest

from test_bundle_endpoint import _token, client, db  # noqa: F401  (fixtures)
import server


async def _update_one(self, query, update):
    from test_bundle_endpoint import _matches
    for doc in self.docs:
        if _matches(doc, query):
            doc.update(update.get("$set", {}))
            return


@pytest.fixture(autouse=True)
def _writable(db, monkeypatch):
    monkeypatch.setattr(type(db.evidence), "update_one", _update_one, raising=False)
    # Uploaded documents carry their project and milestone; the fixtures omit them.
    for doc in db.evidence.docs:
        doc.update(project_id="p1", milestone_id="m1")


@pytest.mark.parametrize("decision", ["Approved", "Rejected"])
def test_reviewer_decision_is_recorded_and_audited(db, client, decision):
    doc_id = db.evidence.docs[0]["id"]
    res = client.post(f"/api/evidence/{doc_id}/review", json={"decision": decision},
                      headers=_token(server.ROLE_REVIEWER))
    assert res.status_code == 200, res.text
    assert db.evidence.docs[0]["status"] == decision
    [entry] = db.audit_trail.docs
    assert entry["action"] == "EVIDENCE_REVIEWED" and entry["resulting_state"] == decision


@pytest.mark.parametrize("decision", ["approved", "Attested", "", "Approved; DROP"])
def test_other_decisions_are_refused_and_change_nothing(db, client, decision):
    doc_id = db.evidence.docs[0]["id"]
    before = db.evidence.docs[0]["status"]
    res = client.post(f"/api/evidence/{doc_id}/review", json={"decision": decision},
                      headers=_token(server.ROLE_REVIEWER))
    assert res.status_code == 422
    assert db.evidence.docs[0]["status"] == before
    assert db.audit_trail.docs == []


def test_only_reviewers_review(db, client):
    doc_id = db.evidence.docs[0]["id"]
    for role in (server.ROLE_ADMIN, server.ROLE_AUDITOR):
        res = client.post(f"/api/evidence/{doc_id}/review", json={"decision": "Approved"},
                          headers=_token(role))
        assert res.status_code == 403
