"""Prepare the local backend for the end-to-end runs.

    docker compose -f e2e/compose.yml up -d
    python e2e/stack.py               # writes e2e/.secrets/backend.env, creates the bucket, seeds the demo projects
    python e2e/stack.py --serve       # then runs the backend on http://127.0.0.1:8011 with that environment

The backend runs in pilot mode (TALA_PILOT_MODE=1, so every document must be
approved by a reviewer before attestation) with two-party attestation on.
Staff passwords are random and stay in e2e/.secrets/backend.env.
"""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRETS = ROOT / "e2e/.secrets"
ENV_FILE = SECRETS / "backend.env"
PORT = 8011


def read_env(path: Path) -> dict:
    out = {}
    for line in path.read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            out[k] = v
    return out


def write_env() -> dict:
    config = json.loads((ROOT / "e2e/testnet.json").read_text())
    env = {
        "MONGO_URL": "mongodb://127.0.0.1:27018", "DB_NAME": "tala_e2e",
        "JWT_SECRET": secrets.token_urlsafe(32), "CORS_ORIGINS": "http://localhost:3000",
        "ADMIN_EMAIL": "admin@e2e.example.gov.ph", "ADMIN_PASSWORD": secrets.token_urlsafe(16),
        "REVIEWER_EMAIL": "reviewer@e2e.example.gov.ph", "REVIEWER_PASSWORD": secrets.token_urlsafe(16),
        "AUDITOR_EMAIL": "auditor@e2e.example.gov.ph", "AUDITOR_PASSWORD": secrets.token_urlsafe(16),
        "STELLAR_HORIZON_URL": "https://horizon-testnet.stellar.org",
        "STELLAR_NETWORK_PASSPHRASE": "Test SDF Network ; September 2015",
        "S3_BUCKET": "tala-e2e", "S3_ENDPOINT_URL": "http://127.0.0.1:9100", "S3_ADDRESSING_STYLE": "path",
        "AWS_REGION": "us-east-1", "AWS_ACCESS_KEY_ID": "tala-e2e", "AWS_SECRET_ACCESS_KEY": "tala-e2e-local-only",
        "TALA_PILOT_MODE": "1",
        "TALA_TWO_PARTY_ACCOUNT": config["account"],
        "TALA_REVIEWER_PUBLIC_KEY": config["signers"]["reviewer"],
    }
    env.update(read_env(SECRETS / "tala.env"))
    ENV_FILE.write_text("".join(f"{k}={v}\n" for k, v in env.items()))
    return env


def main(argv) -> int:
    env = read_env(ENV_FILE) if ENV_FILE.exists() else write_env()
    full = {**os.environ, **env}
    if "--serve" in argv:
        return subprocess.call([sys.executable, "-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", str(PORT)],
                               cwd=ROOT / "backend", env=full)
    import boto3
    s3 = boto3.client("s3", endpoint_url=env["S3_ENDPOINT_URL"], region_name="us-east-1",
                      aws_access_key_id=env["AWS_ACCESS_KEY_ID"], aws_secret_access_key=env["AWS_SECRET_ACCESS_KEY"])
    if env["S3_BUCKET"] not in [b["Name"] for b in s3.list_buckets().get("Buckets", [])]:
        s3.create_bucket(Bucket=env["S3_BUCKET"])
    seed = "import seed_data; seed_data.build_and_insert(); print('seeded')"
    return subprocess.call([sys.executable, "-c", seed], cwd=ROOT / "backend", env=full)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
