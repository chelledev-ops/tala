"""Summarise recorded verification attempts as a Markdown report.

Reads the attempt records verification_study.py wrote and reports, without
editing them: whether the study's requirements are met, every attempt's
outcome and transaction reference, the exceptions raised, and how well the
results reproduced across participants and environments.
"""
from __future__ import annotations

from collections import defaultdict
from statistics import median

import verification_study as vs

MIN_INDEPENDENT_ATTEMPTS = 10


def _short(value: str | None, n: int = 12) -> str:
    return f"{value[:n]}…" if value else "—"


def _label(package: dict) -> str:
    """Package code plus a short id: codes alone are not unique (PKG-2026-010)."""
    pid = package.get("package_id") or ""
    return f"{package.get('package_code') or '—'} ({pid[:8]})" if pid else (package.get("package_code") or "—")


def _tx_link(tx: dict) -> str:
    if not tx.get("tx_hash"):
        return "—"
    url = tx.get("explorer_url") or f"https://stellar.expert/explorer/testnet/tx/{tx['tx_hash']}"
    return f"[`{_short(tx['tx_hash'])}`]({url})"


def requirements(records: list[dict]) -> list[tuple[str, bool, str]]:
    """(requirement, met, evidence) for the study's acceptance criteria."""
    independent = [r for r in records if r["participant"]["counts_as_independent"]]
    people = sorted({r["participant"]["id"] for r in independent})
    unchanged_match = [r for r in independent if not r.get("modification") and r["outcome"] == vs.MATCH]
    controlled = [r for r in independent if r.get("modification") and r["expected"] == vs.MISMATCH
                  and r["outcome"] == vs.MISMATCH]
    return [
        (f"At least {MIN_INDEPENDENT_ATTEMPTS} attempts by participants who did not finalize the package",
         len(independent) >= MIN_INDEPENDENT_ATTEMPTS,
         f"{len(independent)} independent attempts by {len(people)} participants"
         + (f" ({', '.join(people)})" if people else "")),
        ("An unchanged package reproduces the hash committed on Testnet",
         bool(unchanged_match), f"{len(unchanged_match)} matching attempts"),
        ("A controlled modification produces a mismatch",
         bool(controlled), f"{len(controlled)} detected modifications"),
        ("Every attempt ended as expected",
         all(r["as_expected"] for r in independent) and bool(independent),
         f"{sum(not r['as_expected'] for r in independent)} unexpected outcomes" if independent
         else "no independent attempts yet"),
    ]


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return out


def attempts_section(records: list[dict]) -> list[str]:
    rows = []
    for i, r in enumerate(records, 1):
        rows.append([
            i, r["started_at"][:16].replace("T", " "), r["participant"]["id"], r["participant"]["role"],
            _label(r["package"]),
            r["modification"]["key"] if r.get("modification") else "none",
            r["expected"], r["outcome"] + ("" if r["as_expected"] else " ⚠"),
            f"`{_short(r['reconstruction'].get('commitment'))}`",
            f"`{_short(r['transaction'].get('onchain_commitment'))}`",
            _tx_link(r["transaction"]),
        ])
    return _table(["#", "When (UTC)", "Participant", "Role", "Package", "Modification", "Expected",
                   "Outcome", "Reconstructed", "On-chain", "Transaction"], rows)


def transactions_section(records: list[dict]) -> list[str]:
    seen = {}
    for r in records:
        tx = r["transaction"]
        if tx.get("tx_hash") and tx["tx_hash"] not in seen:
            seen[tx["tx_hash"]] = (r["package"], tx)
    rows = [[_label(p), f"`{p.get('package_id')}`", f"`{h}`", tx.get("ledger") or "—",
             tx.get("method") or "—", f"`{tx.get('onchain_commitment') or '—'}`",
             f"[Horizon]({tx['horizon_url']}) · [Explorer]({tx['explorer_url']})" if tx.get("horizon_url") else "—"]
            for h, (p, tx) in sorted(seen.items(), key=lambda kv: kv[1][0].get("package_code") or "")]
    return _table(["Package", "Package id", "Transaction", "Ledger", "Method", "Committed SHA-256", "Links"], rows)


def exceptions_section(records: list[dict]) -> list[str]:
    grouped = defaultdict(list)
    for i, r in enumerate(records, 1):
        for e in r["exceptions"]:
            grouped[e].append(f"#{i}")
    if not grouped:
        return ["No exceptions were recorded."]
    return [f"- {e} (attempts {', '.join(ids)})" for e, ids in sorted(grouped.items())]


def reproducibility_section(records: list[dict]) -> list[str]:
    groups = defaultdict(list)
    for r in records:
        key = (r["package"].get("package_id"), r["modification"]["key"] if r.get("modification") else "none")
        groups[key].append(r)
    rows = []
    for (pid, mod), rs in sorted(groups.items(), key=lambda kv: (kv[1][0]["package"].get("package_code") or "", kv[0][1])):
        hashes = {r["reconstruction"].get("commitment") for r in rs}
        snaps = {r["snapshot"]["sha256"] for r in rs}
        envs = {(r["environment"].get("os"), r["environment"].get("python")) for r in rs}
        agree = sum(1 for r in rs if r["reconstruction"].get("implementations_agree"))
        rows.append([_label(rs[0]["package"]), mod, len(rs),
                     len({r["participant"]["id"] for r in rs}), len(hashes), len(snaps), len(envs),
                     f"{agree}/{len(rs)}",
                     "n/a (not rebuilt)" if hashes == {None} else "yes" if len(hashes) == 1 else "**no**"])
    lines = _table(["Package", "Modification", "Attempts", "Participants", "Distinct hashes",
                    "Distinct snapshots", "Environments", "Implementations agree", "Reproduced"], rows)
    durations = [r.get("duration_ms") for r in records if r.get("duration_ms") is not None]
    envs = sorted({f"{r['environment'].get('os')} / Python {r['environment'].get('python')} / "
                   f"stellar-sdk {r['environment'].get('stellar_sdk')}" for r in records})
    lines += ["", f"Environments used: {'; '.join(envs) if envs else 'none'}."]
    if durations:
        lines.append(f"Attempt duration: median {median(durations):.0f} ms, longest {max(durations)} ms.")
    return lines


def render(records: list[dict], rejected: dict[str, list[str]] | None = None,
           pilot: list[dict] | None = None, title: str = "TALA verification study") -> str:
    lines = [f"# {title}", ""]
    lines += ["## Requirements", ""]
    for name, met, evidence in requirements(records):
        lines.append(f"- {'✅' if met else '❌'} {name}: {evidence}")
    for heading, body in [("Attempts", attempts_section(records) if records else ["No attempts recorded yet."]),
                          ("Transaction references", transactions_section(records) if records else ["—"]),
                          ("Exceptions", exceptions_section(records)),
                          ("Reproducibility", reproducibility_section(records) if records else ["—"])]:
        lines += ["", f"## {heading}", ""] + body
    if pilot:
        outcomes = ", ".join(f"{sum(r['outcome'] == o for r in pilot)} {o}" for o in vs.OUTCOMES
                             if any(r["outcome"] == o for r in pilot))
        lines += ["", "## Pilot runs (tooling checks, not counted above)", "",
                  f"{len(pilot)} runs: {outcomes}. {sum(r['as_expected'] for r in pilot)} ended as expected.", ""]
        lines += attempts_section(pilot)
        lines += ["", "### Pilot reproducibility", ""] + reproducibility_section(pilot)
        lines += ["", "### Pilot exceptions", ""] + exceptions_section(pilot)
    if rejected:
        lines += ["", "## Rejected records", ""]
        lines += [f"- `{name}`: {'; '.join(problems)}" for name, problems in sorted(rejected.items())]
    return "\n".join(lines) + "\n"
