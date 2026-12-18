// The browser verifier: same code as the command line, run in the page.
// SPDX-License-Identifier: MIT
import { createHorizon } from "./src/stellar.js";
import { FULL_MATCH, MANIFEST_MATCH, MISMATCH, SIGNED_MATCH, verifyBundle } from "./src/verify.js";
import { readZip } from "./src/zip.js";

const $ = (id) => document.getElementById(id);
const MEANING = {
  [FULL_MATCH]: "Every document is present and unchanged, the manifest matches the commitment on Stellar, and both required signatures are valid.",
  [MANIFEST_MATCH]: "The manifest matches the commitment on Stellar and both signatures are valid, but some document files were not provided. Their hashes are recorded; the files themselves were not checked. This is a lower level of assurance.",
  [SIGNED_MATCH]: "Horizon has no record of this transaction (for example after a Testnet reset), but the proof inside the bundle shows that both TALA and the reviewer signed a transaction carrying this commitment. This does not show the network accepted it; confirm the two keys independently.",
  [MISMATCH]: "This bundle is not the one recorded on Stellar, or the attestation was not signed by both parties. See the failed checks below.",
};

function row(table, cells, cls) {
  const tr = document.createElement("tr");
  cells.forEach((text, k) => {
    const td = document.createElement("td");
    td.textContent = text;
    if (k === cells.length - 1 && cls) td.className = cls;
    tr.append(td);
  });
  $(table).querySelector("tbody").append(tr);
}

function item(list, text, cls) {
  const li = document.createElement("li");
  li.textContent = text;
  if (cls) li.className = cls;
  $(list).append(li);
}

function show(report) {
  for (const id of ["checks", "requests", "history", "facts"]) $(id).replaceChildren();
  for (const id of ["documents", "signers"]) $(id).querySelector("tbody").replaceChildren();
  const v = $("verdict");
  v.textContent = report.result;
  v.className = "verdict " + ({ [FULL_MATCH]: "v-full", [MANIFEST_MATCH]: "v-manifest", [MISMATCH]: "v-mismatch", [SIGNED_MATCH]: "v-signed" }[report.result] || "v-other");
  v.dataset.result = report.result;
  $("meaning").textContent = MEANING[report.result] || report.notes.at(-1) || "";
  const facts = [["Commitment", report.commitment], ["Transaction", report.stellar?.tx_hash], ["Ledger", report.stellar?.ledger],
    ["Method", report.stellar?.method], ["Attestation account", report.stellar?.account], ["Recorded", report.stellar?.created_at]];
  for (const [k, val] of facts) {
    if (val == null) continue;
    const dt = document.createElement("dt");
    dt.textContent = k;
    const dd = document.createElement("dd");
    dd.textContent = val;
    $("facts").append(dt, dd);
  }
  for (const d of report.documents) row("documents", [`${d.name} (${d.document_id})`, d.status], d.status.replaceAll(" ", "-"));
  $("signers-block").hidden = !report.signers;
  for (const s of report.signers || []) row("signers", [s.role, s.key, s.signed ? "valid" : "missing"], s.signed ? "verified" : "mismatch");
  for (const h of report.signerHistory) item("history", `${h.ledger_time} · ${h.change} · tx ${h.tx}`);
  for (const c of report.checks) item("checks", `${c.ok ? "PASS" : "FAIL"} ${c.check}`, c.ok ? "pass" : "fail");
  for (const n of report.notes) item("checks", `NOTE ${n}`);
  for (const r of report.requests) item("requests", `GET ${r}`);
  if (!report.requests.length) item("requests", "None");
  $("result").hidden = false;
}

async function run(file) {
  $("verdict").textContent = "Checking…";
  $("result").hidden = false;
  try {
    const files = await readZip(new Uint8Array(await file.arrayBuffer()));
    const horizon = createHorizon($("horizon").value);
    show(await verifyBundle(files, { horizon, allowSingleParty: $("single").checked }));
  } catch (e) {
    show({ result: MISMATCH, checks: [{ ok: false, check: `the bundle can be read (${e.message})` }], notes: [], documents: [], signerHistory: [], requests: [] });
  }
}

$("file").addEventListener("change", (e) => e.target.files[0] && run(e.target.files[0]));
const drop = $("drop");
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); e.dataTransfer.files[0] && run(e.dataTransfer.files[0]); });
