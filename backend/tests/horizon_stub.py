"""A stand-in for stellar_sdk.Server that serves recorded Horizon responses."""
from stellar_sdk import Network
from stellar_sdk.exceptions import NotFoundError


class _Call:
    def __init__(self, fn):
        self._fn = fn

    def call(self):
        return self._fn()


class _Transactions:
    def __init__(self, stub):
        self._stub = stub

    def transaction(self, tx_hash):
        def fetch():
            self._stub.fetched.append(tx_hash)
            if tx_hash not in self._stub.txs:
                raise NotFoundError(_Response(404))
            return self._stub.txs[tx_hash]
        return _Call(fetch)


class _Response:
    def __init__(self, status):
        self.status_code = status
        self.text = "{}"
        self.headers = {}
        self.url = "stub"

    def json(self):
        return {}


class HorizonStub:
    horizon_url = "https://horizon-testnet.stellar.org"

    def __init__(self, txs=None, passphrase=Network.TESTNET_NETWORK_PASSPHRASE):
        self.txs = dict(txs or {})
        self.passphrase = passphrase
        self.fetched = []

    def root(self):
        return _Call(lambda: {"network_passphrase": self.passphrase})

    def transactions(self):
        return _Transactions(self)
