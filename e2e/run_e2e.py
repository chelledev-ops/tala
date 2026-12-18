"""End-to-end Testnet runs through the two-party flow (e2e/README.md).

Each run goes through TALA's API on the local pilot-mode backend and the
public Stellar Testnet:

  1. the administrator uploads synthetic evidence files to a milestone
  2. the reviewer approves each document (pilot mode requires it)
  3. the administrator creates the evidence package
  4. TALA builds the attestation transaction and signs it (prepare)
  5. the reviewer signs the same transaction with the reviewer's key and sends it (co-sign)
  6. TALA submits it; Testnet accepts it only with both signatures
  7. the auditor exports the bundle
  8. the standalone JavaScript verifier and the bundle's own verify.py check it against Horizon
  9. the transaction on Horizon is inspected: only the 32-byte commitment is on-chain

The reviewer's key is read from e2e/.secrets/reviewer.env, which stands in for
the reviewer's wallet. It is never sent to TALA: only the signed XDR is.

    python e2e/run_e2e.py --runs 10            # writes e2e/runs/RUN-NN.json and e2e/bundles/*.zip
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import io
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from stellar_sdk import Keypair  # noqa: E402

import two_party as tp  # noqa: E402

API = "http://127.0.0.1:8011/api"
HORIZON = "https://horizon-testnet.stellar.org"
RUNS = ROOT / "e2e/runs"
BUNDLES = ROOT / "e2e/bundles"
SECRETS = ROOT / "e2e/.secrets"


def read_env(path: Path) -> dict:
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def call(method: str, path: str, token: str | None = None, body=None, raw: bool = False,
         form: tuple[dict, tuple[str, bytes, str]] | None = None):
    headers = {"Accept": "application/json"}
    data = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if form is not None:
        fields, (filename, content, ctype) = form
        boundary = uuid.uuid4().hex
        parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()]
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                     f"Content-Type: {ctype}\r\n\r\n".encode() + content + b"\r\n")
        data = b"".join(parts) + f"--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    req = urllib.request.Request(API + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = resp.read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"{method} {path} -> {exc.code}: {exc.read().decode()[:300]}") from exc
    return payload if raw else json.loads(payload)


def login(env: dict, role: str) -> str:
    return call("POST", "/auth/login", body={"email": env[f"{role}_EMAIL"], "password": env[f"{role}_PASSWORD"]})["token"]


def synthetic_files(run_id: str, milestone: dict) -> list[tuple[str, str, str, bytes, str]]:
    """Two or three non-sensitive demonstration documents for one run."""
    stamp = now()
    header = f"TALA end-to-end test {run_id} · {stamp}\nSYNTHETIC DEMONSTRATION DOCUMENT. Not a government record.\n"
    files = [
        (f"Accomplishment report ({run_id})", "Accomplishment Report", f"{run_id}-accomplishment.txt",
         (header + f"Milestone: {milestone['title']}\nProgress recorded for testing only.\n").encode(), "text/plain"),
        (f"Site inspection notes ({run_id})", "Inspection Report", f"{run_id}-inspection.csv",
         (f"run,item,result\n{run_id},drainage,ok\n{run_id},asphalt,ok\n").encode(), "text/csv"),
    ]
    if int(run_id[-2:]) % 2 == 0:
        files.append((f"Photo log ({run_id})", "Photo", f"{run_id}-photo.png",
                      b"\x89PNG\r\n\x1a\n" + run_id.encode() + stamp.encode(), "image/png"))
    return files


def horizon_json(path: str) -> dict:
    req = urllib.request.Request(HORIZON + path, headers={"Accept": "application/json", "User-Agent": "tala-e2e"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def onchain_footprint(tx_hash: str) -> dict:
    """Everything the attestation put on the ledger, to show no evidence or personal data is there."""
    ops = horizon_json(f"/transactions/{tx_hash}/operations")["_embedded"]["records"]
    tx = horizon_json(f"/transactions/{tx_hash}")
    return {
        "memo_type": tx["memo_type"],
        "memo_hex": base64.b64decode(tx["memo"]).hex(),
        "operations": [{"type": o["type"], "name": o.get("name"),
                        "value_bytes": len(base64.b64decode(o["value"])) if o.get("value") else None} for o in ops],
        "signature_count": len(tx["signatures"]),
    }


def run_js_verifier(bundle: Path) -> dict:
    out = subprocess.run(["node", str(ROOT / "verifier/cli.mjs"), str(bundle), "--json"],
                         capture_output=True, text=True, encoding="utf-8")
    report = json.loads(out.stdout)
    return {"exit": out.returncode, "result": report["result"],
            "documents": [{"id": d["document_id"], "status": d["status"]} for d in report["documents"]],
            "signers": report["signers"], "requests": report["requests"],
            "failed_checks": [c["check"] for c in report["checks"] if not c["ok"]]}


def run_python_verifier(bundle: Path) -> dict:
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(bundle) as z:
        z.extractall(tmp)
        folder = next(Path(tmp).iterdir())
        out = subprocess.run([sys.executable, str(folder / "verify.py"), "--online", "--json"],
                             capture_output=True, text=True, encoding="utf-8")
    report = json.loads(out.stdout)
    return {"exit": out.returncode, "result": report["result"],
            "failed_checks": [c["check"] for c in report["checks"] if not c["ok"]]}


def one_run(n: int, env: dict, reviewer: Keypair, tokens: dict, projects: list[dict]) -> dict:
    run_id = f"RUN-{n:02d}"
    t0 = time.monotonic()
    steps = []

    def step(name, **info):
        steps.append({"step": name, "at": now(), **info})

    project = projects[(n - 1) % len(projects)]
    detail = call("GET", f"/projects/{project['id']}")
    milestone = detail["milestones"][min(n % 3, len(detail["milestones"]) - 1)]

    doc_ids = []
    for name, dtype, filename, content, ctype in synthetic_files(run_id, milestone):
        doc = call("POST", f"/milestones/{milestone['id']}/evidence", tokens["ADMIN"],
                   form=({"name": name, "document_type": dtype}, (filename, content, ctype)))
        doc_ids.append(doc["id"])
        step("evidence uploaded", document_id=doc["id"], sha256=doc["sha256"], bytes=len(content))
    for doc_id in doc_ids:
        call("POST", f"/evidence/{doc_id}/review", tokens["REVIEWER"], body={"decision": "Approved"})
    step("documents approved by the reviewer", count=len(doc_ids))

    pkg = call("POST", "/packages", tokens["ADMIN"],
               body={"project_id": project["id"], "milestone_id": milestone["id"], "document_ids": doc_ids})
    step("package created", package_id=pkg["id"], package_code=pkg["package_code"], commitment=pkg["sha256"])

    prepared = call("POST", f"/packages/{pkg['id']}/two-party/prepare", tokens["ADMIN"])
    step("TALA built and signed the attestation", tx_hash=prepared["tx_hash"])

    signed = tp.sign_xdr(prepared["xdr"], reviewer)  # in the reviewer's wallet; TALA never sees the key
    attested = call("POST", f"/packages/{pkg['id']}/two-party/cosign", tokens["REVIEWER"], body={"signed_xdr": signed})
    step("reviewer co-signed; Testnet accepted", tx_hash=attested["stellar_tx"], ledger=attested["stellar_ledger"])

    zipped = call("GET", f"/packages/{pkg['id']}/bundle", tokens["AUDITOR"], raw=True)
    BUNDLES.mkdir(parents=True, exist_ok=True)
    bundle_path = BUNDLES / f"{run_id}-{pkg['package_code']}.zip"
    bundle_path.write_bytes(zipped)
    step("bundle exported by the auditor", path=bundle_path.relative_to(ROOT).as_posix(), bytes=len(zipped))

    hosted = call("GET", f"/verify/{project['id']}/{pkg['id']}")
    js = run_js_verifier(bundle_path)
    py = run_python_verifier(bundle_path)
    step("verified", javascript=js["result"], python=py["result"], tala_hosted=hosted["result"])

    footprint = onchain_footprint(attested["stellar_tx"])
    passed = (js["result"] == "FULL MATCH" and py["result"] == "VERIFIED" and hosted["result"] == "VERIFIED"
              and footprint["signature_count"] == 2 and footprint["memo_hex"] == pkg["sha256"])
    return {
        "run": run_id, "started_at": steps[0]["at"], "seconds": round(time.monotonic() - t0, 1),
        "project": {"id": project["id"], "code": project["project_code"], "name": project["name"]},
        "milestone": {"id": milestone["id"], "title": milestone["title"]},
        "package": {"id": pkg["id"], "code": pkg["package_code"], "documents": len(doc_ids)},
        "commitment": pkg["sha256"],
        "stellar": {"tx_hash": attested["stellar_tx"], "ledger": attested["stellar_ledger"],
                    "account": attested["two_party_account"], "signers": attested["two_party_signers"],
                    "explorer_url": attested["explorer_url"]},
        "bundle": bundle_path.relative_to(ROOT).as_posix(),
        "verification": {"javascript": js, "python_verify_py": py, "tala_hosted": hosted["result"]},
        "onchain_footprint": footprint,
        "steps": steps,
        "passed": passed,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--start", type=int, default=None, help="first run number (default: after the last recorded run)")
    args = parser.parse_args()
    env = read_env(SECRETS / "backend.env")
    reviewer = Keypair.from_secret(read_env(SECRETS / "reviewer.env")["REVIEWER_SECRET_KEY"])
    tokens = {role: login(env, role) for role in ("ADMIN", "REVIEWER", "AUDITOR")}
    projects = sorted(call("GET", "/projects"), key=lambda p: p["project_code"])
    RUNS.mkdir(parents=True, exist_ok=True)
    start = args.start or len(list(RUNS.glob("RUN-*.json"))) + 1
    failures = 0
    for n in range(start, start + args.runs):
        try:
            record = one_run(n, env, reviewer, tokens, projects)
        except Exception as exc:  # record the failure; it is part of the log
            record = {"run": f"RUN-{n:02d}", "started_at": now(), "passed": False, "error": str(exc)}
        (RUNS / f"{record['run']}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        failures += not record["passed"]
        print(f"{record['run']}: {'PASS' if record['passed'] else 'FAIL'} "
              f"{record.get('stellar', {}).get('tx_hash', record.get('error', ''))}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
