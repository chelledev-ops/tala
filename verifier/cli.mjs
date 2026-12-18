#!/usr/bin/env node
// tala-verify: check a TALA evidence bundle against Stellar without TALA.
//
//   node cli.mjs bundle.zip                    # read the attestation from Horizon Testnet
//   node cli.mjs tala-bundle-PKG-2026-001/     # an extracted bundle folder
//   node cli.mjs bundle.zip --horizon=https://my-horizon.example
//   node cli.mjs bundle.zip --offline          # local checks only, no network
//   node cli.mjs bundle.zip --json             # machine-readable result
//   node cli.mjs bundle.zip --allow-single-party   # older bundles signed by TALA alone
//
// The only host it contacts is the Horizon server (horizon-testnet.stellar.org
// unless --horizon says otherwise). Every request is listed in the output.
// Exit status: 0 FULL MATCH, MANIFEST MATCH, SIGNED MATCH or NOT ATTESTED; 1 MISMATCH; 2 bad usage.
// SIGNED MATCH: Horizon has no record (e.g. after a Testnet reset) but the bundle's proof checks out.
//
// SPDX-License-Identifier: MIT

import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative, resolve, sep } from "node:path";
import { pathToFileURL } from "node:url";

import { createHorizon, DEFAULT_HORIZON } from "./src/stellar.js";
import { readZip } from "./src/zip.js";
import { MISMATCH, verifyBundle } from "./src/verify.js";

const USAGE = readFileSync(new URL(import.meta.url), "utf8")
  .split("\n")
  .slice(1, 16)
  .map((l) => l.replace(/^\/\/ ?/, ""))
  .join("\n");

function readFolder(root) {
  const files = {};
  const walk = (dir) => {
    for (const name of readdirSync(dir)) {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) walk(path);
      else files[relative(root, path).split(sep).join("/")] = new Uint8Array(readFileSync(path));
    }
  };
  walk(root);
  return files;
}

export async function main(argv) {
  const flags = argv.filter((a) => a.startsWith("--"));
  const args = argv.filter((a) => !a.startsWith("--"));
  const known = (f) => ["--json", "--offline", "--allow-single-party", "--help"].includes(f) || f.startsWith("--horizon=");
  if (args.length !== 1 || flags.some((f) => !known(f)) || flags.includes("--help")) {
    console.error(USAGE);
    return 2;
  }
  let files;
  try {
    files = statSync(args[0]).isDirectory() ? readFolder(args[0]) : await readZip(readFileSync(args[0]));
  } catch (e) {
    console.error(`Cannot read bundle ${args[0]}: ${e.message}`);
    return 2;
  }
  const horizonFlag = flags.find((f) => f.startsWith("--horizon="));
  const horizon = flags.includes("--offline") ? null : createHorizon(horizonFlag ? horizonFlag.split("=", 2)[1] : DEFAULT_HORIZON);
  const report = await verifyBundle(files, { horizon, allowSingleParty: flags.includes("--allow-single-party") });

  if (flags.includes("--json")) {
    console.log(JSON.stringify(report, null, 2));
  } else {
    console.log(`Commitment (SHA-256 of manifest.json): ${report.commitment ?? "-"}`);
    if (report.stellar) console.log(`Stellar transaction: ${report.stellar.tx_hash} (ledger ${report.stellar.ledger ?? "?"}, ${report.stellar.method})`);
    console.log("");
    for (const c of report.checks) console.log(`[${c.ok ? "PASS" : "FAIL"}] ${c.check}`);
    for (const n of report.notes) console.log(`[NOTE] ${n}`);
    if (report.documents.length) {
      console.log("\nDocuments:");
      for (const d of report.documents) console.log(`  ${d.status.padEnd(15)} ${d.name} (${d.document_id})`);
    }
    if (report.signers) {
      console.log("\nSigners at the attestation's ledger (read from Horizon):");
      for (const s of report.signers) console.log(`  ${s.role.padEnd(9)} ${s.key} weight ${s.weight} ${s.signed ? "signed" : "DID NOT SIGN"}`);
    }
    if (report.signerHistory.length) {
      console.log("\nSigner changes before the attestation:");
      for (const h of report.signerHistory) console.log(`  ${h.ledger_time}  ${h.change}  (tx ${h.tx})`);
    }
    console.log(`\nRequests made (${report.requests.length}), all to ${horizon ? horizon.base : "no host: offline"}:`);
    for (const r of report.requests) console.log(`  GET ${r}`);
    console.log(`\nResult: ${report.result}`);
  }
  return report.result === MISMATCH ? 1 : 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  main(process.argv.slice(2)).then((code) => process.exit(code));
}
