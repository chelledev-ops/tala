"""Standalone verifications with TALA's website and API blocked at the network level.

    python e2e/blocked_verify.py                  # every bundle in e2e/bundles/
    python e2e/blocked_verify.py e2e/bundles/RUN-01-*.zip

Each bundle is verified inside a fresh Docker container (node:22-alpine) in which:

  - talaapp.ph, www.talaapp.ph and api.talaapp.ph resolve to 0.0.0.0 (DNS sinkhole), and
  - every IP address those names resolve to on the host is dropped by iptables
    (OUTPUT, IPv4 and IPv6), so TALA is unreachable even by address, and
  - host.docker.internal resolves to 0.0.0.0, so the local TALA backend used
    for the end-to-end runs is unreachable too.

Before verifying, the container proves the block: HTTPS requests to talaapp.ph,
to its addresses and to the local backend must fail, while Horizon must answer.
The verifier then runs with only the bundle file and Horizon. Its own request
log, and the probes, are saved to e2e/blocked/BLOCKED-NN.json.
"""
from __future__ import annotations

import datetime as dt
import json
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "e2e/blocked"
IMAGE = "node:22-alpine"
TALA_HOSTS = ["talaapp.ph", "www.talaapp.ph", "api.talaapp.ph"]

SCRIPT = r"""
set -u
apk add --no-cache iptables ip6tables >/dev/null 2>&1 || { echo "PROBE iptables-install FAILED"; exit 3; }
for ip in $TALA_V4; do iptables -A OUTPUT -d "$ip" -j DROP; done
for ip in $TALA_V6; do ip6tables -A OUTPUT -d "$ip" -j DROP 2>/dev/null || true; done
probe() {  # name url : prints PROBE name blocked|REACHABLE
  if wget -q -T 6 -t 1 -O /dev/null "$2" 2>/dev/null; then echo "PROBE $1 REACHABLE"; else echo "PROBE $1 blocked"; fi
}
probe talaapp.ph https://talaapp.ph/
probe api.talaapp.ph https://api.talaapp.ph/api/
for ip in $TALA_V4; do probe "talaapp.ph-by-address-$ip" "https://$ip/"; done
probe local-backend http://host.docker.internal:8011/api/
if wget -q -T 15 -t 2 -O /dev/null https://horizon-testnet.stellar.org/ ; then echo "PROBE horizon reachable"; else echo "PROBE horizon UNREACHABLE"; fi
echo "IPTABLES $(iptables -S OUTPUT | tr '\n' ';')"
echo "VERIFY-BEGIN"
node /verifier/cli.mjs "/bundles/$BUNDLE" --json
echo "VERIFY-EXIT $?"
"""


def resolve(host: str) -> tuple[set[str], set[str]]:
    v4, v6 = set(), set()
    try:
        for family, _, _, _, addr in socket.getaddrinfo(host, 443):
            (v4 if family == socket.AF_INET else v6).add(addr[0])
    except socket.gaierror:
        pass
    return v4, v6


def verify(bundle: Path, number: int, v4: set[str], v6: set[str]) -> dict:
    started = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    cmd = ["docker", "run", "--rm", "--cap-add=NET_ADMIN",
           *[f"--add-host={h}:0.0.0.0" for h in TALA_HOSTS], "--add-host=host.docker.internal:0.0.0.0",
           "-v", f"{ROOT / 'verifier'}:/verifier:ro", "-v", f"{bundle.parent}:/bundles:ro",
           "-e", f"BUNDLE={bundle.name}", "-e", f"TALA_V4={' '.join(sorted(v4))}", "-e", f"TALA_V6={' '.join(sorted(v6))}",
           IMAGE, "sh", "-c", SCRIPT]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=300)
    head, _, rest = proc.stdout.partition("VERIFY-BEGIN\n")
    body, _, tail = rest.rpartition("VERIFY-EXIT ")
    probes = {}
    iptables = ""
    for line in head.splitlines():
        if line.startswith("PROBE "):
            name, state = line[6:].rsplit(" ", 1)
            probes[name] = state
        elif line.startswith("IPTABLES "):
            iptables = line[9:]
    try:
        report = json.loads(body)
    except ValueError:
        report = {"result": "ERROR", "checks": [], "requests": [], "documents": [], "signers": None}
    requests = report.get("requests", [])
    tala_blocked = all(v == "blocked" for k, v in probes.items() if k != "horizon") and len(probes) >= 4
    return {
        "verification": f"BLOCKED-{number:02d}",
        "started_at": started,
        "bundle": bundle.relative_to(ROOT).as_posix(),
        "container": IMAGE,
        "blocked_hosts": TALA_HOSTS + ["host.docker.internal"],
        "dropped_addresses": sorted(v4) + sorted(v6),
        "iptables_output_rules": iptables,
        "probes": probes,
        "tala_unreachable": tala_blocked,
        "horizon_reachable": probes.get("horizon") == "reachable",
        "result": report.get("result"),
        "exit": int(tail.strip() or -1) if tail.strip().lstrip("-").isdigit() else None,
        "documents": [{"id": d["document_id"], "status": d["status"]} for d in report.get("documents", [])],
        "signers": report.get("signers"),
        "requests": requests,
        "requests_to_tala": [r for r in requests if "talaapp" in r or "8011" in r],
        "failed_checks": [c["check"] for c in report.get("checks", []) if not c["ok"]],
        "stderr_tail": proc.stderr[-500:],
    }


def control() -> dict:
    """The same probe with no block, so 'blocked' above means the block did it."""
    sh = ('wget -q -T 8 -t 1 -O /dev/null https://talaapp.ph/ && echo reachable || echo unreachable')
    proc = subprocess.run(["docker", "run", "--rm", IMAGE, "sh", "-c", sh], capture_output=True, text=True, timeout=120)
    return {"run_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "container": IMAGE,
            "block": "none", "talaapp.ph": proc.stdout.strip()}


def main(argv) -> int:
    bundles = [Path(a).resolve() for a in argv] or sorted((ROOT / "e2e/bundles").glob("RUN-*.zip"))
    v4, v6 = set(), set()
    for host in TALA_HOSTS:
        a, b = resolve(host)
        v4 |= a
        v6 |= b
    OUT.mkdir(parents=True, exist_ok=True)
    ctl = control()
    (OUT / "control.json").write_text(json.dumps(ctl, indent=2) + "\n", encoding="utf-8")
    print(f"control (no block): talaapp.ph {ctl['talaapp.ph']}")
    start = len(list(OUT.glob("BLOCKED-*.json"))) + 1
    bad = 0
    for k, bundle in enumerate(bundles):
        record = verify(bundle, start + k, v4, v6)
        (OUT / f"{record['verification']}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        ok = record["tala_unreachable"] and not record["requests_to_tala"] and record["result"] in ("FULL MATCH", "MANIFEST MATCH")
        bad += not ok
        print(f"{record['verification']} {bundle.name}: {record['result']} · TALA blocked={record['tala_unreachable']} "
              f"· requests={len(record['requests'])} (to TALA: {len(record['requests_to_tala'])})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
