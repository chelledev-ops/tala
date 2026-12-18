"""Create the Testnet keys and the two-party attestation account for the end-to-end runs.

    python e2e/setup_two_party.py            # once; refuses to overwrite existing keys

Makes three fresh Testnet keypairs and funds them with Friendbot:

  - TALA's attestation key (the backend's STELLAR_SECRET_KEY)
  - the reviewer's key, written to its own file for the reviewer to hold
  - the attestation account, whose master key is given weight 0

then configures the account as spec/attestation/two-party-v1.md §1 requires.
Public keys go to e2e/testnet.json (committed). Secret keys go to
e2e/.secrets/ (git-ignored) and are never printed.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from stellar_sdk import Keypair, Server  # noqa: E402

import two_party as tp  # noqa: E402

HORIZON = "https://horizon-testnet.stellar.org"
SECRETS = ROOT / "e2e/.secrets"
CONFIG = ROOT / "e2e/testnet.json"


def friendbot(public_key: str) -> None:
    req = urllib.request.Request(f"https://friendbot.stellar.org/?addr={public_key}",
                                 headers={"User-Agent": "tala-e2e"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        resp.read()


def main() -> int:
    if CONFIG.exists() or SECRETS.exists():
        print("e2e/testnet.json or e2e/.secrets/ already exists; not overwriting", file=sys.stderr)
        return 1
    tala, reviewer, account = Keypair.random(), Keypair.random(), Keypair.random()
    for kp in (tala, reviewer, account):
        friendbot(kp.public_key)
    server = Server(HORIZON)
    res = tp.configure_account(server, account, tala.public_key, reviewer.public_key)
    state = tp.account_signers(server, account.public_key)

    SECRETS.mkdir(parents=True)
    (SECRETS / "tala.env").write_text(f"STELLAR_PUBLIC_KEY={tala.public_key}\nSTELLAR_SECRET_KEY={tala.secret}\n")
    (SECRETS / "reviewer.env").write_text(f"REVIEWER_PUBLIC_KEY={reviewer.public_key}\nREVIEWER_SECRET_KEY={reviewer.secret}\n")
    # The account's master key has weight 0 after setup; it is kept only so the setup can be audited.
    (SECRETS / "account-master.env").write_text(f"ACCOUNT_SECRET_KEY={account.secret}\n")

    config = {
        "network": "testnet",
        "horizon": HORIZON,
        "account": account.public_key,
        "signers": {"tala": tala.public_key, "reviewer": reviewer.public_key},
        "setup_tx": res["hash"],
        "setup_explorer_url": f"https://stellar.expert/explorer/testnet/tx/{res['hash']}",
        "account_explorer_url": f"https://stellar.expert/explorer/testnet/account/{account.public_key}",
        "signers_after_setup": state["signers"],
        "thresholds_after_setup": state["thresholds"],
    }
    CONFIG.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    print(f"two-party account {account.public_key} configured in tx {res['hash']}")
    print(f"signers {state['signers']} thresholds {state['thresholds']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
