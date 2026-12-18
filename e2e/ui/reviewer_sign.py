"""Stand-in for the reviewer's wallet in the UI walkthrough: sign the XDR on stdin with the reviewer key.

The key is read from e2e/.secrets/reviewer.env and never printed; only the signed XDR is written to stdout.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from stellar_sdk import Keypair  # noqa: E402

import two_party as tp  # noqa: E402

env = dict(line.split("=", 1) for line in (ROOT / "e2e/.secrets/reviewer.env").read_text().splitlines() if "=" in line)
print(tp.sign_xdr(sys.stdin.read().strip(), Keypair.from_secret(env["REVIEWER_SECRET_KEY"])))
