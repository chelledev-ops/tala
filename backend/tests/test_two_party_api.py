"""The two-party prepare and co-sign routes through the real FastAPI app.

The database and Horizon are fakes, so no transaction leaves this machine.
"""
import os

import pytest

pytest.importorskip("httpx")

from stellar_sdk import Account, Keypair  # noqa: E402

_TALA = Keypair.random()
_REVIEWER = Keypair.random()
_ACCOUNT = Keypair.random().public_key
for key, value in {
    "MONGO_URL": "mongodb://localhost:27017", "DB_NAME": "tala_test", "JWT_SECRET": "test-secret-for-the-two-party-tests-only",
    "STELLAR_HORIZON_URL": "https://horizon-testnet.stellar.org",
    "STELLAR_NETWORK_PASSPHRASE": "Test SDF Network ; September 2015",
    "STELLAR_PUBLIC_KEY": _TALA.public_key, "STELLAR_SECRET_KEY": _TALA.secret,
}.items():
    os.environ.setdefault(key, value)

from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import bundle_fixtures as fx  # noqa: E402
import server  # noqa: E402
import two_party as tp  # noqa: E402

# Another test module may have set the Stellar key first; sign as the key the server actually uses.
_TALA = server.ss._keypair


def _matches(doc, query):
    for key, cond in query.items():
        if isinstance(cond, dict) and "$in" in cond:
            if doc.get(key) not in cond["$in"]:
                return False
        elif isinstance(cond, dict) and "$ne" in cond:
            if doc.get(key) == cond["$ne"]:
                return False
        elif doc.get(key) != cond:
            return False
    return True


class _Cursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, *_a):
        return self

    async def to_list(self, _n):
        return [dict(d) for d in self.docs]


class _Collection:
    def __init__(self, docs=()):
        self.docs = [dict(d) for d in docs]

    async def find_one(self, query, _projection=None):
        return next((dict(d) for d in self.docs if _matches(d, query)), None)

    def find(self, query, _projection=None):
        return _Cursor([d for d in self.docs if _matches(d, query)])

    async def insert_one(self, doc):
        self.docs.append(dict(doc))

    async def update_one(self, query, change):
        for d in self.docs:
            if _matches(d, query):
                d.update(change["$set"])
                return

    async def update_many(self, query, change):
        for d in self.docs:
            if _matches(d, query):
                d.update(change["$set"])


class _DB:
    def __init__(self):
        self.packages = _Collection([fx.package(None)])
        self.projects = _Collection([fx.PROJECT])
        self.milestones = _Collection([fx.MILESTONE])
        self.evidence = _Collection(fx.DOCUMENTS)
        self.audit_trail = _Collection()


class _Horizon:
    """Loads the account with a fixed sequence and records what is submitted."""

    def __init__(self, reject=None):
        self.submitted = []
        self.reject = reject

    def load_account(self, account_id):
        return Account(account_id, 4242)

    def submit_transaction(self, env):
        if self.reject:
            raise self.reject
        self.submitted.append(env)
        return {"hash": env.hash_hex(), "ledger": 777}


HISTORY = [{"type": "set_options", "paging_token": "1", "source_account": _ACCOUNT, "master_key_weight": 0}]


@pytest.fixture
def horizon(monkeypatch):
    fake = _Horizon()
    monkeypatch.setattr(server.ss, "_server", lambda: fake)
    monkeypatch.setattr(server.tp, "signer_history", lambda _server, account, tx_hash: HISTORY)
    return fake


@pytest.fixture
def db(monkeypatch, horizon):
    fake = _DB()
    monkeypatch.setattr(server, "db", fake)
    monkeypatch.setenv("TALA_TWO_PARTY_ACCOUNT", _ACCOUNT)
    monkeypatch.setenv("TALA_REVIEWER_PUBLIC_KEY", _REVIEWER.public_key)
    return fake


@pytest.fixture
def client():
    return TestClient(server.app)


def _token(role):
    user = {"id": "u1", "email": f"{role.split()[-1].lower()}@example.gov.ph", "name": "Test", "role": role}
    return {"Authorization": f"Bearer {auth.create_access_token(user)}"}


ADMIN = _token(server.ROLE_ADMIN)
REVIEWER = _token(server.ROLE_REVIEWER)


def _prepare(client):
    res = client.post("/api/packages/pkg-1/two-party/prepare", headers=ADMIN)
    assert res.status_code == 200, res.text
    return res.json()


def test_tala_signs_first_and_the_reviewer_completes_the_attestation(db, client, horizon):
    prepared = _prepare(client)
    commitment = server.ev.compute_package_hash(fx.PROJECT, fx.MILESTONE, fx.DOCUMENTS)[1]
    assert prepared["commitment"] == commitment
    assert prepared["signers"] == {"tala": _TALA.public_key, "reviewer": _REVIEWER.public_key}

    signed = tp.sign_xdr(prepared["xdr"], _REVIEWER)  # done in the reviewer's own wallet
    res = client.post("/api/packages/pkg-1/two-party/cosign", headers=REVIEWER, json={"signed_xdr": signed})
    assert res.status_code == 200, res.text
    pkg = res.json()
    assert pkg["status"] == "Attested"
    assert pkg["stellar_method"] == "two_party"
    assert pkg["stellar_tx"] == prepared["tx_hash"]
    assert pkg["two_party_account"] == _ACCOUNT
    (env,) = horizon.submitted
    assert tp.signed_by(env, _TALA.public_key) and tp.signed_by(env, _REVIEWER.public_key)
    actions = [a["action"] for a in db.audit_trail.docs]
    assert actions == ["TWO_PARTY_ATTESTATION_PREPARED", "TWO_PARTY_ATTESTATION_CONFIRMED"]
    proof = db.packages.docs[0]["two_party_proof"]
    assert proof["envelope_xdr"] == env.to_xdr() and proof["signer_history"] == HISTORY


def test_attestation_succeeds_even_if_the_history_cannot_be_read(db, client, monkeypatch):
    def broken(*_a):
        raise OSError("horizon down")
    monkeypatch.setattr(server.tp, "signer_history", broken)
    prepared = _prepare(client)
    res = client.post("/api/packages/pkg-1/two-party/cosign", headers=REVIEWER,
                      json={"signed_xdr": tp.sign_xdr(prepared["xdr"], _REVIEWER)})
    assert res.status_code == 200
    assert res.json()["two_party_proof"]["signer_history"] is None


def test_tala_alone_cannot_complete_it(db, client, horizon):
    prepared = _prepare(client)
    res = client.post("/api/packages/pkg-1/two-party/cosign", headers=REVIEWER, json={"signed_xdr": prepared["xdr"]})
    assert res.status_code == 400
    assert "reviewer" in res.json()["detail"]
    assert horizon.submitted == []


def test_only_a_reviewer_can_send_the_cosigned_transaction(db, client):
    prepared = _prepare(client)
    signed = tp.sign_xdr(prepared["xdr"], _REVIEWER)
    res = client.post("/api/packages/pkg-1/two-party/cosign", headers=ADMIN, json={"signed_xdr": signed})
    assert res.status_code == 403


def test_only_an_administrator_can_prepare(db, client):
    res = client.post("/api/packages/pkg-1/two-party/prepare", headers=REVIEWER)
    assert res.status_code == 403


def test_a_package_changed_after_tala_signed_is_refused(db, client, horizon):
    prepared = _prepare(client)
    db.evidence.docs[0]["name"] = "Edited after signing"
    signed = tp.sign_xdr(prepared["xdr"], _REVIEWER)
    res = client.post("/api/packages/pkg-1/two-party/cosign", headers=REVIEWER, json={"signed_xdr": signed})
    assert res.status_code == 409
    assert horizon.submitted == []


def test_cosign_needs_a_prepared_attestation(db, client):
    res = client.post("/api/packages/pkg-1/two-party/cosign", headers=REVIEWER, json={"signed_xdr": "x"})
    assert res.status_code == 409


def test_unconfigured_two_party_says_so(db, client, monkeypatch):
    monkeypatch.delenv("TALA_TWO_PARTY_ACCOUNT")
    res = client.post("/api/packages/pkg-1/two-party/prepare", headers=ADMIN)
    assert res.status_code == 503


def test_a_network_rejection_is_reported_with_its_codes(db, client, horizon):
    from stellar_sdk.exceptions import BadRequestError

    class _Resp:
        status_code = 400
        text = ""
        url = ""

        def json(self):
            return {"extras": {"result_codes": {"transaction": "tx_bad_auth"}}}

    prepared = _prepare(client)
    horizon.reject = BadRequestError(_Resp())
    signed = tp.sign_xdr(prepared["xdr"], _REVIEWER)
    res = client.post("/api/packages/pkg-1/two-party/cosign", headers=REVIEWER, json={"signed_xdr": signed})
    assert res.status_code == 502
    assert "tx_bad_auth" in res.json()["detail"]


def test_the_public_config_names_the_keys_a_wallet_must_match(db, client):
    res = client.get("/api/two-party/config")
    assert res.status_code == 200
    assert res.json() == {"enabled": True, "network_passphrase": tp.NETWORK_PASSPHRASE, "account": _ACCOUNT,
                          "signers": {"tala": _TALA.public_key, "reviewer": _REVIEWER.public_key}}


def test_the_config_says_when_two_party_is_off(db, client, monkeypatch):
    monkeypatch.delenv("TALA_REVIEWER_PUBLIC_KEY")
    assert client.get("/api/two-party/config").json() == {"enabled": False}


def test_the_reviewer_sees_what_waits_for_a_signature(db, client):
    assert client.get("/api/two-party/pending", headers=REVIEWER).json() == []
    prepared = _prepare(client)
    (item,) = client.get("/api/two-party/pending", headers=REVIEWER).json()
    assert item["package_code"] == "PKG-2026-001"
    assert item["xdr"] == prepared["xdr"] and item["unchanged"] is True
    assert [d["id"] for d in item["documents"]] == ["d1", "d2", "d3"]
    assert item["expires_at"]


def test_the_queue_warns_when_the_package_changed_after_tala_signed(db, client):
    _prepare(client)
    db.evidence.docs[0]["name"] = "Edited after signing"
    (item,) = client.get("/api/two-party/pending", headers=REVIEWER).json()
    assert item["unchanged"] is False and item["current_commitment"] != item["commitment"]


def test_a_cosigned_package_leaves_the_queue(db, client):
    prepared = _prepare(client)
    client.post("/api/packages/pkg-1/two-party/cosign", headers=REVIEWER,
                json={"signed_xdr": tp.sign_xdr(prepared["xdr"], _REVIEWER)})
    assert client.get("/api/two-party/pending", headers=REVIEWER).json() == []


def test_only_reviewers_read_the_queue(db, client):
    assert client.get("/api/two-party/pending", headers=ADMIN).status_code == 403


def test_tala_cannot_attest_alone_while_two_party_is_on(db, client, horizon):
    res = client.post("/api/packages/pkg-1/attest", headers=ADMIN)
    assert res.status_code == 409
    assert horizon.submitted == []
