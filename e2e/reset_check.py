"""Check that two-party bundles stay verifiable after a Testnet reset.

    python e2e/reset_check.py                      # bundles in e2e/bundles/ that carry a proof
    python e2e/reset_check.py e2e/bundles/RUN-13-*.zip

A reset erases Testnet's history, so Horizon answers 404 for the attestation
transaction and the account. This script stands up a local stub Horizon that
answers 404 to everything, exactly what a verifier sees after a reset, and runs
the standalone verifier against it. Each bundle must give SIGNED MATCH from the
proof it carries (spec/attestation/two-party-v1.md §6), also fully offline; and
changed copies must give MISMATCH:

  - a document's contents edited
  - the reviewer's signature removed from the proof's envelope
  - the proof's signer history edited so one party could sign alone

Writes e2e/reset/results.json and e2e/RESET_CHECK.md.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import http.server
import io
import json
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from stellar_sdk import TransactionEnvelope  # noqa: E402

import two_party as tp  # noqa: E402

OUT = ROOT / "e2e/reset"


class Reset(http.server.BaseHTTPRequestHandler):
    """Horizon after a Testnet reset: nothing is known."""

    seen: list[str] = []

    def do_GET(self):  # noqa: N802
        Reset.seen.append(self.path)
        body = json.dumps({"type": "https://stellar.org/horizon-errors/not_found", "status": 404}).encode()
        self.send_response(404)
        self.send_header("Content-Type", "application/problem+json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def load(path: Path):
    with zipfile.ZipFile(path) as z:
        root = z.namelist()[0].split("/", 1)[0]
        return root, {n.split("/", 1)[1]: z.read(n) for n in z.namelist()}


def save(root, files, name) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in sorted(files):
            z.writestr(zipfile.ZipInfo(f"{root}/{rel}", (1980, 1, 1, 0, 0, 0)), files[rel])
    return path


def resum(files):
    files["SHA256SUMS"] = ("\n".join(f"{hashlib.sha256(files[p]).hexdigest()}  {p}" for p in sorted(files) if p != "SHA256SUMS") + "\n").encode()


def edit_proof(files, change):
    index = json.loads(files["bundle.json"])
    change(index["stellar"]["proof"], index)
    files["bundle.json"] = json.dumps(index, indent=2, ensure_ascii=False).encode()
    resum(files)


def verify(path: Path, *flags) -> dict:
    out = subprocess.run(["node", str(ROOT / "verifier/cli.mjs"), str(path), "--json", *flags],
                         capture_output=True, text=True, encoding="utf-8")
    r = json.loads(out.stdout)
    return {"result": r["result"], "exit": out.returncode, "requests": r["requests"],
            "signers": [(s["role"], s["signed"]) for s in (r.get("signers") or [])],
            "failed": [c["check"] for c in r["checks"] if not c["ok"]][:3]}


def main(argv) -> int:
    bundles = [Path(a).resolve() for a in argv] or [
        b for b in sorted((ROOT / "e2e/bundles").glob("RUN-*.zip"))
        if json.loads(load(b)[1]["bundle.json"])["stellar"].get("proof")]
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Reset)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stub = f"http://127.0.0.1:{server.server_address[1]}"
    rows = []

    def row(bundle, case, path, expected, *flags):
        r = verify(path, *flags)
        rows.append({"bundle": bundle.name, "case": case, "file": path.relative_to(ROOT).as_posix(),
                     "expected": expected, **r, "as_expected": r["result"] == expected})
        print(f"{bundle.name} · {case}: {r['result']} (expected {expected})")

    for bundle in bundles:
        root, files = load(bundle)
        row(bundle, "after a reset: Horizon knows nothing", bundle, "SIGNED MATCH", f"--horizon={stub}")
        row(bundle, "fully offline", bundle, "SIGNED MATCH", "--offline")

        changed = dict(files)
        doc = next(p for p in changed if p.startswith("documents/"))
        changed[doc] += b"\nedited after attestation"
        resum(changed)
        row(bundle, "a document edited", save(root, changed, f"{bundle.stem}-edited-document"), "MISMATCH", f"--horizon={stub}")

        def drop_reviewer(proof, index):
            env = TransactionEnvelope.from_xdr(proof["envelope_xdr"], tp.NETWORK_PASSPHRASE)
            from stellar_sdk import Keypair
            hint = Keypair.from_public_key(index["stellar"]["signers"]["reviewer"]).signature_hint()
            env.signatures = [s for s in env.signatures if s.signature_hint != hint]
            proof["envelope_xdr"] = env.to_xdr()
        one = dict(files)
        edit_proof(one, drop_reviewer)
        row(bundle, "reviewer's signature removed from the proof", save(root, one, f"{bundle.stem}-tala-only-proof"),
            "MISMATCH", f"--horizon={stub}")

        def single_party_history(proof, _index):
            proof["signer_history"] = [op for op in proof["signer_history"]
                                       if op.get("master_key_weight") is None and op.get("med_threshold") is None]
        weak = dict(files)
        edit_proof(weak, single_party_history)
        row(bundle, "signer history edited so one party could sign alone", save(root, weak, f"{bundle.stem}-one-party-history"),
            "MISMATCH", f"--horizon={stub}")

    server.shutdown()
    ok = sum(r["as_expected"] for r in rows)
    meta = {"run_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "stub_horizon": "local server answering 404 to every request", "requests_seen_by_stub": len(Reset.seen)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Verifying after a Testnet reset",
        "",
        f"Generated by [`reset_check.py`](reset_check.py) on {meta['run_at']}.",
        "",
        "After a Testnet reset, Horizon has no record of the attestation transaction or the account. To test that",
        "case now, the verifier was pointed at a local stub Horizon that answers 404 to every request, and also run with",
        "`--offline`. Two-party bundles carry the signed envelope and the account's signer history",
        "([two-party v1 §6](../spec/attestation/two-party-v1.md#6-history-and-testnet-resets)), so they can still be checked.",
        "",
        f"**{ok} of {len(rows)} checks gave the expected result.**",
        "",
        "| Bundle | Case | Expected | Result | Signers (role, signed) |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        sig = ", ".join(f"{role} {'✓' if s else '✗'}" for role, s in r["signers"]) or "-"
        lines.append(f"| {r['bundle']} | {r['case']} | {r['expected']} | {r['result']} {'✅' if r['as_expected'] else '❌'} | {sig} |")
    lines += [
        "",
        "`SIGNED MATCH` is weaker than a match on the ledger: it shows that both keys signed a transaction carrying the",
        "commitment, under the signer set TALA recorded, but not that the network accepted the transaction. The two keys",
        "should be confirmed independently, for example from the [verifier guide](../verification/VERIFIER_GUIDE.md).",
        "",
    ]
    (ROOT / "e2e/RESET_CHECK.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"{ok}/{len(rows)} as expected")
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
