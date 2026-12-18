"""Tamper matrix: every scenario, its expected result and the result observed.

    python e2e/tamper.py          # writes e2e/tamper/results.json, e2e/tamper/*.zip and e2e/TAMPER_MATRIX.md

Bundle scenarios start from a real exported bundle (e2e/bundles/RUN-02-*.zip,
three documents, attested by both parties on Testnet), change it the way a
tamperer would (rewriting SHA256SUMS and bundle.json to stay consistent), and
run both the standalone JavaScript verifier and the bundle's own verify.py
against Horizon.

Authorization scenarios submit real transactions to Stellar Testnet from the
two-party account: signed by TALA alone, by the reviewer alone, a signer
rotation signed by TALA alone, and a rotation signed by both (after which an
earlier attestation must still verify and the old reviewer can no longer sign).
The account is rotated back at the end, signed by both parties.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from stellar_sdk import Keypair, Server, TransactionBuilder  # noqa: E402
from stellar_sdk.exceptions import BadRequestError  # noqa: E402

import evidence as ev  # noqa: E402
import two_party as tp  # noqa: E402

OUT = ROOT / "e2e/tamper"
HORIZON = "https://horizon-testnet.stellar.org"
CONFIG = json.loads((ROOT / "e2e/testnet.json").read_text())


def read_env(path: Path) -> dict:
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# ---------- bundle helpers ----------

def load(path: Path) -> tuple[str, dict[str, bytes]]:
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        root = names[0].split("/", 1)[0]
        return root, {n.split("/", 1)[1]: z.read(n) for n in names}


def save(root: str, files: dict[str, bytes], name: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in sorted(files):
            z.writestr(zipfile.ZipInfo(f"{root}/{rel}", (1980, 1, 1, 0, 0, 0)), files[rel])
    return path


def resum(files: dict[str, bytes]) -> None:
    """Rewrite SHA256SUMS for the files present, as a careful tamperer would."""
    lines = [f"{hashlib.sha256(files[p]).hexdigest()}  {p}" for p in sorted(files) if p != "SHA256SUMS"]
    files["SHA256SUMS"] = ("\n".join(lines) + "\n").encode()


def edit_index(files, change) -> None:
    index = json.loads(files["bundle.json"])
    change(index)
    files["bundle.json"] = json.dumps(index, indent=2, ensure_ascii=False).encode()


def edit_manifest(files, change) -> None:
    """Change the manifest and write it back in canonical form, updating bundle.json to match."""
    manifest = json.loads(files["manifest.json"])
    change(manifest)
    manifest["document_count"] = len(manifest["documents"])
    files["manifest.json"] = ev.canonical_bytes(manifest)
    digest = hashlib.sha256(files["manifest.json"]).hexdigest()
    edit_index(files, lambda i: (i["manifest"].update(sha256=digest, size=len(files["manifest.json"])),
                                 i["commitment"].update(recomputed=digest),
                                 i["stellar"].update(commitment=digest)))


def run_js(path: Path, *flags) -> dict:
    out = subprocess.run(["node", str(ROOT / "verifier/cli.mjs"), str(path), "--json", *flags],
                         capture_output=True, text=True, encoding="utf-8")
    r = json.loads(out.stdout)
    return {"result": r["result"], "exit": out.returncode,
            "documents": {d["document_id"][:8]: d["status"] for d in r["documents"]},
            "failed": [c["check"] for c in r["checks"] if not c["ok"]][:4],
            "requests_to_tala": [u for u in r["requests"] if "talaapp" in u]}


def run_py(path: Path) -> dict:
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(path) as z:
        z.extractall(tmp)
        folder = next(Path(tmp).iterdir())
        out = subprocess.run([sys.executable, str(folder / "verify.py"), "--online", "--json"],
                             capture_output=True, text=True, encoding="utf-8")
    r = json.loads(out.stdout)
    return {"result": r["result"], "failed": [c["check"] for c in r["checks"] if not c["ok"]][:4]}


# ---------- scenarios ----------

def bundle_scenarios(base: Path, other: Path) -> list[dict]:
    root, original = load(base)
    index = json.loads(original["bundle.json"])
    docs = [d for d in index["documents"] if d["file"]]
    first = docs[0]["file"]["path"]
    out = []

    def case(sid, title, category, expected_js, expected_py, mutate, flags=(), py=True):
        files = dict(original)
        mutate(files)
        path = save(root, files, sid)
        js = run_js(path, *flags)
        row = {"id": sid, "title": title, "category": category, "bundle": path.relative_to(ROOT).as_posix(),
               "expected": expected_js, "javascript": js}
        if py:
            row["expected_python"] = expected_py
            row["python_verify_py"] = run_py(path)
        row["as_expected"] = js["result"] == expected_js and (not py or row["python_verify_py"]["result"] == expected_py)
        out.append(row)
        print(f"{sid}: {js['result']} (expected {expected_js}){'' if row['as_expected'] else '  <-- UNEXPECTED'}")

    case("T00-unchanged", "Unchanged bundle (control)", "control", "FULL MATCH", "VERIFIED", lambda f: None)

    def modify(f):
        f[first] = f[first] + b"\nAppended after attestation."
        resum(f)
    case("T01-modified-document", "Modified document: a file's contents edited after attestation", "modified document",
         "MISMATCH", "FAILED", modify)

    def add_loose(f):
        f["documents/extra-unattested.pdf"] = b"%PDF-1.4\nA document that was never attested"
        resum(f)
    case("T02-added-document-file", "Added document: an extra file dropped into documents/", "added document",
         "MISMATCH", "VERIFIED", add_loose)

    def add_committed(f):
        data = b"%PDF-1.4\nA document added to the package after attestation"
        f["documents/extra-attested.pdf"] = data
        new = {"document_id": "zz-added", "document_type": "Variation Order", "name": "Variation order (added later)",
               "sha256": hashlib.sha256(data).hexdigest(), "status": "Approved", "uploaded_date": "2026-12-18"}
        edit_manifest(f, lambda m: m["documents"].append(new))
        edit_index(f, lambda i: i["documents"].append({**{k: new[k] for k in ("document_id", "name", "document_type", "sha256")},
                                                         "file_status": "included",
                                                         "file": {"path": "documents/extra-attested.pdf", "sha256": new["sha256"],
                                                                  "size": len(data), "content_type": "application/pdf",
                                                                  "original_filename": "variation.pdf"}}))
        resum(f)
    case("T03-added-document-to-manifest", "Added document: written into the manifest, bundle.json and SHA256SUMS",
         "added document", "MISMATCH", "FAILED", add_committed)

    def remove_file(f):
        del f[first]
        resum(f)
    case("T04-removed-document-file", "Removed document file (bundle without one file)", "removed document",
         "MANIFEST MATCH", "FAILED", remove_file)

    def remove_committed(f):
        victim = docs[-1]
        del f[victim["file"]["path"]]
        edit_manifest(f, lambda m: m.__setitem__("documents", [d for d in m["documents"] if d["document_id"] != victim["document_id"]]))
        edit_index(f, lambda i: i.__setitem__("documents", [d for d in i["documents"] if d["document_id"] != victim["document_id"]]))
        resum(f)
    case("T05-removed-document-from-manifest", "Removed document: deleted from the manifest to hide it",
         "removed document", "MISMATCH", "FAILED", remove_committed)

    for sid, title, change in [
        ("T06-edited-project-name", "Edited metadata: project name", lambda m: m["project"].update(name=m["project"]["name"] + " (revised)")),
        ("T07-edited-milestone-amount", "Edited metadata: milestone amount",
         lambda m: m["milestone"].update(amount=(m["milestone"]["amount"] or 0) + 1_000_000)),
        ("T08-edited-document-status", "Edited metadata: a document's review status",
         lambda m: m["documents"][0].update(status="Rejected")),
        ("T09-edited-document-name", "Edited metadata: a document's name", lambda m: m["documents"][0].update(name="Renamed document")),
    ]:
        def mutate(f, change=change):
            edit_manifest(f, change)
            resum(f)
        case(sid, title, "edited metadata", "MISMATCH", "FAILED", mutate)

    def manifest_only(f):
        for p in list(f):
            if p not in ("bundle.json", "manifest.json"):
                del f[p]
    case("T10-manifest-only", "Manifest-only bundle (holder not authorized for the files)", "partial bundle",
         "MANIFEST MATCH", None, manifest_only, py=False)

    _, other_files = load(other)
    other_tx = json.loads(other_files["bundle.json"])["stellar"]["tx_hash"]

    def other_tx_hash(f):
        edit_index(f, lambda i: i["stellar"].update(tx_hash=other_tx))
        resum(f)
    case("T11-points-at-another-attestation", "Bundle points at another package's real attestation",
         "wrong record", "MISMATCH", "FAILED", other_tx_hash)
    return out


def submit_expect(server, env, label) -> dict:
    try:
        res = server.submit_transaction(env)
        return {"label": label, "accepted": True, "tx_hash": res["hash"], "ledger": res.get("ledger")}
    except BadRequestError as exc:
        return {"label": label, "accepted": False, "tx_hash": env.hash_hex(), "result_codes": tp.rejection_codes(exc)}


def rotation(server, account, add, remove):
    source = server.load_account(account)
    return (TransactionBuilder(source, network_passphrase=tp.NETWORK_PASSPHRASE, base_fee=100)
            .append_ed25519_public_key_signer(add, 1)
            .append_ed25519_public_key_signer(remove, 0)
            .set_timeout(300).build())


def authorization_scenarios(base: Path) -> list[dict]:
    server = Server(HORIZON)
    account = CONFIG["account"]
    tala = Keypair.from_secret(read_env(ROOT / "e2e/.secrets/tala.env")["STELLAR_SECRET_KEY"])
    reviewer = Keypair.from_secret(read_env(ROOT / "e2e/.secrets/reviewer.env")["REVIEWER_SECRET_KEY"])
    commitment = hashlib.sha256(b"TALA tamper matrix: single-party attempt " + now().encode()).hexdigest()
    rows = []

    def row(sid, title, expected, observed, ok, **extra):
        rows.append({"id": sid, "title": title, "category": "single-party authorization", "expected": expected,
                     "observed": observed, "as_expected": ok, **extra})
        print(f"{sid}: {observed} (expected {expected}){'' if ok else '  <-- UNEXPECTED'}")

    for sid, title, signer in [("A01-tala-only", "Attestation signed by TALA alone", tala),
                               ("A02-reviewer-only", "Attestation signed by the reviewer alone", reviewer)]:
        env = tp.build_attestation(server, account, commitment, timeout=300)
        env.sign(signer)
        res = submit_expect(server, env, title)
        code = res.get("result_codes", {}).get("transaction")
        row(sid, title, "rejected by Testnet (tx_bad_auth)", "accepted" if res["accepted"] else f"rejected ({code})",
            not res["accepted"] and code == "tx_bad_auth", submission=res)

    new_reviewer = Keypair.random()  # used only for this rotation, then rotated out; its secret is not kept
    env = rotation(server, account, new_reviewer.public_key, reviewer.public_key)
    env.sign(tala)
    res = submit_expect(server, env, "rotation by TALA alone")
    code = res.get("result_codes", {}).get("transaction")
    row("A03-rotation-by-one-party", "Signer rotation (replace the reviewer) signed by TALA alone",
        "rejected by Testnet (tx_bad_auth)", "accepted" if res["accepted"] else f"rejected ({code})",
        not res["accepted"] and code == "tx_bad_auth", submission=res)

    env = rotation(server, account, new_reviewer.public_key, reviewer.public_key)
    env.sign(tala)
    env.sign(reviewer)
    rotated = submit_expect(server, env, "rotation by both parties")
    js = run_js(base)
    row("A04-earlier-attestation-after-rotation",
        "Signer rotation signed by both; an attestation made before it is verified again",
        "rotation accepted; earlier bundle still FULL MATCH",
        f"rotation {'accepted' if rotated['accepted'] else 'rejected'}; earlier bundle {js['result']}",
        rotated["accepted"] and js["result"] == "FULL MATCH", rotation=rotated, javascript=js)

    env = tp.build_attestation(server, account, commitment, timeout=300)
    env.sign(tala)
    env.sign(reviewer)
    res = submit_expect(server, env, "old reviewer after rotation")
    code = res.get("result_codes", {}).get("transaction")
    row("A05-old-reviewer-after-rotation", "Attestation signed by TALA and the rotated-out reviewer",
        "rejected by Testnet (tx_bad_auth)", "accepted" if res["accepted"] else f"rejected ({code})",
        not res["accepted"] and code == "tx_bad_auth", submission=res)

    env = rotation(server, account, reviewer.public_key, new_reviewer.public_key)
    env.sign(tala)
    env.sign(new_reviewer)
    back = submit_expect(server, env, "rotate back")
    state = tp.account_signers(server, account)
    restored = state["signers"].get(reviewer.public_key) == 1 and new_reviewer.public_key not in state["signers"]
    row("A06-rotate-back", "Rotate the original reviewer back in, signed by TALA and the interim reviewer",
        "accepted; original signers restored", f"{'accepted' if back['accepted'] else 'rejected'}; restored={restored}",
        back["accepted"] and restored, rotation=back, signers_after=state)
    return rows


def write_markdown(meta, rows) -> None:
    ok = sum(r["as_expected"] for r in rows)
    lines = [
        "# Tamper matrix",
        "",
        f"Generated by [`tamper.py`](tamper.py) on {meta['run_at']}. Base bundle: [`{meta['base']}`]({meta['base'].replace('e2e/', '')}),",
        "a real two-party attestation on Stellar Testnet. Every scenario was run; each row shows what was expected and what happened.",
        "Bundle files for each scenario are in [`tamper/`](tamper). Full output: [`tamper/results.json`](tamper/results.json).",
        "",
        f"**{ok} of {len(rows)} scenarios gave the expected result.**",
        "",
        "## Bundle changes",
        "",
        "The tamperer rewrites `SHA256SUMS` and `bundle.json` to keep the bundle consistent with itself, so only the",
        "comparison with Stellar can catch the change. `verify.py` is the Python verifier shipped inside every bundle.",
        "",
        "| # | Scenario | Category | Expected | JavaScript verifier | verify.py | As expected |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        if r["category"] == "single-party authorization":
            continue
        py = r.get("python_verify_py", {}).get("result", "not run")
        lines.append(f"| {r['id'][:3]} | {r['title']} | {r['category']} | {r['expected']} | {r['javascript']['result']} | {py} | "
                     f"{'✅' if r['as_expected'] else '❌'} |")
    lines += [
        "",
        "Notes on the bundle rows:",
        "",
        "- **T02**: `verify.py` (bundle format 1.0) only notes an extra file; the standalone verifier treats any file in",
        "  `documents/` that the manifest does not commit to as a mismatch, because it was never attested.",
        "- **T04, T10**: a missing file is not a change. The standalone verifier reports `MANIFEST MATCH`, a lower level of",
        "  assurance: the manifest was co-signed, but the missing files were not checked, and each is listed as \"not provided\".",
        "  `verify.py` fails T04 because `bundle.json` says the file was exported, so the bundle is not as it left TALA.",
        "- **T03, T05**: adding or removing a document *in the manifest* changes the commitment, so it no longer matches Stellar.",
        "",
        "## Single-party authorization (real Testnet submissions)",
        "",
        "| # | Scenario | Expected | Observed | Transaction | As expected |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        if r["category"] != "single-party authorization":
            continue
        sub = r.get("submission") or r.get("rotation") or {}
        tx = sub.get("tx_hash", "")
        link = f"[`{tx[:12]}…`](https://stellar.expert/explorer/testnet/tx/{tx})" if sub.get("accepted") else (f"`{tx[:12]}…` (not on ledger)" if tx else "")
        lines.append(f"| {r['id'][:3]} | {r['title']} | {r['expected']} | {r['observed']} | {link} | {'✅' if r['as_expected'] else '❌'} |")
    lines += [
        "",
        "Rejected transactions never reach the ledger, so they have no Stellar Expert page; the hash and Horizon's result",
        "code are recorded in `tamper/results.json`. The verifier side of single-party authorization (a bundle whose",
        "transaction was signed by one party, or whose account one party could use alone) is covered by",
        "`verifier/test/verify.test.mjs`, with real signed transactions.",
        "",
    ]
    (ROOT / "e2e/TAMPER_MATRIX.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    bundles = sorted((ROOT / "e2e/bundles").glob("RUN-*.zip"))
    base = next(b for b in bundles if b.name.startswith("RUN-02-"))
    other = next(b for b in bundles if b.name.startswith("RUN-03-"))
    rows = bundle_scenarios(base, other)
    if "--no-network-writes" not in sys.argv:
        rows += authorization_scenarios(next(b for b in bundles if b.name.startswith("RUN-01-")))
    meta = {"run_at": now(), "base": base.relative_to(ROOT).as_posix(), "account": CONFIG["account"]}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=2) + "\n", encoding="utf-8")
    write_markdown(meta, rows)
    ok = sum(r["as_expected"] for r in rows)
    print(f"{ok}/{len(rows)} scenarios as expected")
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
