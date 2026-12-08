#!/usr/bin/env python3
"""Command line for the TALA verification study (protocol: verification/README.md).

    python study.py packages                          # the study's packages and their finalizers
    python study.py snapshot PKG-2026-002 --out snap.json
    python study.py attempt --snapshot snap.json --participant P01 --role reviewer \\
        --confirm-not-finalizer [--modify document_digest] [--out ../verification/attempts]
    python study.py modifications                     # the controlled modifications
    python study.py report [--attempts DIR] [--pilot DIR] [--out FILE]

Exit status: 0 on success (for attempt: the outcome was the expected one),
1 when an attempt ends unexpectedly or a step fails, 2 on bad usage.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import attestation_lookup as al
import controlled_changes as cc
import public_snapshot as ps
import study_report as sr
import verification_study as vs

STUDY_DIR = Path(__file__).resolve().parent.parent / "verification"
STUDY_FILE = STUDY_DIR / "study.json"


def load_study(path: Path = STUDY_FILE) -> dict:
    """The study plan: packages in scope and who finalized each (pseudonyms only)."""
    if not path.exists():
        return {"packages": []}
    return json.loads(path.read_text(encoding="utf-8"))


def finalizers_for(study: dict, package_id: str) -> list[str]:
    for entry in study.get("packages", []):
        if entry.get("package_id") == package_id:
            return list(entry.get("finalized_by", []))
    return []


def cmd_packages(args) -> int:
    study = load_study(Path(args.study))
    for p in study.get("packages", []):
        print(f"{p['package_code']:<14} {p['package_id']}  tx {p.get('tx_hash', '—')[:12]}…  "
              f"finalized by {', '.join(p.get('finalized_by', [])) or '—'}  [{p.get('status', '')}]")
    return 0


def cmd_snapshot(args) -> int:
    snapshot = ps.take_snapshot(args.package, api=args.api)
    digest = ps.save(snapshot, args.out)
    print(f"Saved {snapshot['package']['package_code']} ({snapshot['package']['id']}) to {args.out}")
    print(f"Snapshot file SHA-256: {digest}")
    for source in snapshot["sources"]:
        print(f"  {source['url']}  {source['sha256']}")
    return 0


def cmd_modifications(args) -> int:
    for key, m in cc.MODIFICATIONS.items():
        print(f"{key:<16} expect {m.expect:<8} {m.description}")
    return 0


def cmd_attempt(args) -> int:
    snapshot = ps.load(args.snapshot)
    study = load_study(Path(args.study))
    finalized_by = finalizers_for(study, snapshot["package"]["id"])
    if args.finalized_by:
        finalized_by += [f.strip() for f in args.finalized_by.split(",") if f.strip()]
    participant = {"id": args.participant, "role": args.role, "did_not_finalize": args.confirm_not_finalizer}
    try:
        record = vs.run_attempt(snapshot, participant, finalized_by=finalized_by,
                                modification=args.modify, horizon=args.horizon, notes=args.notes or "")
    except ValueError as exc:  # includes IndependenceError
        print(f"Attempt not run: {exc}", file=sys.stderr)
        return 1
    path = vs.save_attempt(record, args.out)
    rec, tx = record["reconstruction"], record["transaction"]
    print(f"Package         {record['package']['package_code']} ({record['package']['package_id']})")
    if record["modification"]:
        print(f"Modification    {record['modification']['key']}: {record['modification']['description']}")
    print(f"Reconstructed   {rec['commitment'] or '—'}")
    print(f"On Stellar      {tx.get('onchain_commitment') or '—'}")
    print(f"Transaction     {tx.get('tx_hash') or '—'} (ledger {tx.get('ledger')}, {tx.get('method') or '—'})")
    for e in record["exceptions"]:
        print(f"Exception       {e}")
    print(f"Outcome         {record['outcome']} (expected {record['expected']})")
    print(f"Recorded in     {path}")
    return 0 if record["as_expected"] else 1


def cmd_report(args) -> int:
    records, rejected = vs.load_attempts(args.attempts) if Path(args.attempts).exists() else ([], {})
    pilot = vs.load_attempts(args.pilot)[0] if args.pilot and Path(args.pilot).exists() else None
    text = sr.render(records, rejected, pilot)
    if args.out:
        Path(args.out).write_bytes(text.encode("utf-8"))
        print(f"Wrote {args.out}")
    else:
        sys.stdout.write(text)
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="study.py", description=__doc__.split("\n\n")[0])
    p.add_argument("--study", default=str(STUDY_FILE), help="study plan (default: verification/study.json)")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("packages", help="list the study's packages").set_defaults(fn=cmd_packages)
    sub.add_parser("modifications", help="list controlled modifications").set_defaults(fn=cmd_modifications)

    s = sub.add_parser("snapshot", help="save a package's public records")
    s.add_argument("package", help="package id, or a package code used by only one package")
    s.add_argument("--out", required=True)
    s.add_argument("--api", default=ps.DEFAULT_API)
    s.set_defaults(fn=cmd_snapshot)

    a = sub.add_parser("attempt", help="reconstruct, look up on Stellar, compare and record")
    a.add_argument("--snapshot", required=True)
    a.add_argument("--participant", required=True, help="your roster pseudonym, e.g. P04")
    a.add_argument("--role", required=True, choices=vs.ROLES)
    a.add_argument("--confirm-not-finalizer", action="store_true",
                   help="confirm you did not create or attest this package")
    a.add_argument("--modify", choices=sorted(cc.MODIFICATIONS), help="apply a controlled modification first")
    a.add_argument("--finalized-by", help="extra finalizer pseudonyms, comma separated")
    a.add_argument("--horizon", default=al.DEFAULT_HORIZON)
    a.add_argument("--notes", help="observations to keep with the record")
    a.add_argument("--out", default=str(STUDY_DIR / "attempts"))
    a.set_defaults(fn=cmd_attempt)

    r = sub.add_parser("report", help="summarise recorded attempts")
    r.add_argument("--attempts", default=str(STUDY_DIR / "attempts"))
    r.add_argument("--pilot", default=str(STUDY_DIR / "pilot"))
    r.add_argument("--out")
    r.set_defaults(fn=cmd_report)
    return p


def main(argv: list[str] | None = None) -> int:
    # Reports and results use symbols (✅, —, …) that a Windows console code page can't encode.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
