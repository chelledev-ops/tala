"""The tamper demo is audited as a demo, so a verifier can tell it from a real change.

PKG-2026-004 on the live site is deliberately tampered (seed_data.py). Its
audit entry used to read EVIDENCE_REVIEWED, which made the resulting mismatch
look like an ordinary review.
"""
from test_bundle_endpoint import _token, client, db  # noqa: F401  (fixtures)
import server


async def _update_one(self, query, update):
    from test_bundle_endpoint import _matches
    for doc in self.docs:
        if _matches(doc, query):
            doc.update(update.get("$set", {}))
            for key in update.get("$unset", {}):
                doc.pop(key, None)
            return


def test_tamper_and_restore_are_audited_as_demo_actions(db, client, monkeypatch):
    monkeypatch.setattr(type(db.evidence), "update_one", _update_one, raising=False)
    headers = _token(server.ROLE_ADMIN)
    original = db.evidence.docs[0]["name"]

    assert client.post("/api/demo/tamper/pkg-1", headers=headers).status_code == 200
    assert db.evidence.docs[0]["name"] == "[TAMPERED] " + original
    assert client.post("/api/demo/restore/pkg-1", headers=headers).status_code == 200
    assert db.evidence.docs[0]["name"] == original

    actions = [e["action"] for e in db.audit_trail.docs]
    assert actions == ["DEMO_TAMPER_APPLIED", "DEMO_TAMPER_RESTORED"]
    assert "EVIDENCE_REVIEWED" not in actions
