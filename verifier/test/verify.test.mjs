// The verifier end to end on real signed transactions (test/fixtures/make_fixtures.py),
// with Horizon replaced by a fake that serves the fixtures.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { createHorizon } from "../src/stellar.js";
import { FULL_MATCH, MANIFEST_MATCH, MISMATCH, NOT_ATTESTED, OFFLINE, SIGNED_MATCH, verifyBundle } from "../src/verify.js";

const FX = JSON.parse(readFileSync(new URL("./fixtures/fixtures.json", import.meta.url), "utf8"));
const HORIZON = "https://horizon-testnet.stellar.org";
const enc = new TextEncoder();
const dec = new TextDecoder();

const files = (which = "bundle") =>
  Object.fromEntries(Object.entries(FX[which]).map(([k, v]) => [k, Uint8Array.from(Buffer.from(v, "base64"))]));

/** A fake Horizon serving one transaction (under the bundle's hash) and one operations history. */
function horizon({ tx = "both", ops = "two_party", txHash, status } = {}) {
  const body = FX.transactions[tx];
  const fetchImpl = async (url) => {
    const u = new URL(url);
    if (status) return new Response("{}", { status });
    if (u.pathname.startsWith("/transactions/")) return Response.json(body);
    if (u.pathname.endsWith("/operations")) {
      const records = u.searchParams.get("cursor") ? [] : FX.operations[ops];
      return Response.json({ _embedded: { records }, _links: { next: { href: `${HORIZON}${u.pathname}?cursor=1` } } });
    }
    return new Response("{}", { status: 404 });
  };
  return createHorizon(HORIZON, fetchImpl);
}

const failed = (r) => r.checks.filter((c) => !c.ok).map((c) => c.check);

/** Edit a JSON file in the bundle and rewrite its SHA256SUMS line, as a careful tamperer would. */
async function editJson(f, path, change) {
  const value = JSON.parse(dec.decode(f[path]));
  change(value);
  f[path] = enc.encode(JSON.stringify(value));
  const digest = Buffer.from(await crypto.subtle.digest("SHA-256", f[path])).toString("hex");
  const sums = dec.decode(f.SHA256SUMS).split("\n").map((l) => (l.endsWith(`  ${path}`) ? `${digest}  ${path}` : l));
  f.SHA256SUMS = enc.encode(sums.join("\n"));
}

test("a complete two-party bundle is a FULL MATCH and names both signers", async () => {
  const r = await verifyBundle(files("full_bundle"), { horizon: horizon({ tx: "full" }) });
  assert.equal(r.result, FULL_MATCH, failed(r).join("; "));
  assert.deepEqual(r.signers.map((s) => [s.role, s.key, s.signed]).sort(), [
    ["reviewer", FX.keys.reviewer, true],
    ["tala", FX.keys.tala, true],
  ]);
  assert.ok(r.documents.every((d) => d.status === "verified"));
  assert.equal(r.signerHistory.length, 4);
});

test("a bundle missing a document file is a MANIFEST MATCH", async () => {
  const r = await verifyBundle(files(), { horizon: horizon() });
  assert.equal(r.result, MANIFEST_MATCH, failed(r).join("; "));
  assert.deepEqual(r.documents.map((d) => d.status), ["verified", "verified", "not provided"]);
});

test("a manifest-only bundle is a MANIFEST MATCH", async () => {
  const f = files("full_bundle");
  const only = { "bundle.json": f["bundle.json"], "manifest.json": f["manifest.json"] };
  const r = await verifyBundle(only, { horizon: horizon({ tx: "full" }) });
  assert.equal(r.result, MANIFEST_MATCH, failed(r).join("; "));
  assert.ok(r.documents.every((d) => d.status === "not provided"));
});

test("a modified document is a MISMATCH", async () => {
  const f = files("full_bundle");
  f["documents/d1.pdf"] = enc.encode("%PDF-1.4\nedited");
  const r = await verifyBundle(f, { horizon: horizon({ tx: "full" }) });
  assert.equal(r.result, MISMATCH);
  assert.equal(r.documents.find((d) => d.document_id === "d1").status, "mismatch");
});

test("an added document file is a MISMATCH", async () => {
  const f = files("full_bundle");
  f["documents/extra.pdf"] = enc.encode("not attested");
  const r = await verifyBundle(f, { horizon: horizon({ tx: "full" }) });
  assert.equal(r.result, MISMATCH);
  assert.ok(failed(r).includes("documents/extra.pdf is not part of the attested package"));
});

test("edited metadata, re-canonicalized, no longer matches Stellar", async () => {
  const f = files("full_bundle");
  const m = dec.decode(f["manifest.json"]).replace("San Isidro Barangay Road", "San Isidro Barangay Bridge");
  f["manifest.json"] = enc.encode(m);
  const r = await verifyBundle(f, { horizon: horizon({ tx: "full" }) });
  assert.equal(r.result, MISMATCH);
  assert.ok(failed(r).includes("the transaction's hash memo is this commitment"));
});

test("a transaction signed by TALA alone is a MISMATCH", async () => {
  const f = files();
  await editJson(f, "bundle.json", (b) => (b.stellar.tx_hash = FX.transactions.tala_only.hash));
  const r = await verifyBundle(f, { horizon: horizon({ tx: "tala_only" }) });
  assert.equal(r.result, MISMATCH);
  assert.ok(failed(r).includes("every required signer signed"));
  assert.equal(r.signers.find((s) => s.role === "reviewer").signed, false);
});

test("an account one party could use alone is a MISMATCH", async () => {
  const r = await verifyBundle(files(), { horizon: horizon({ ops: "single_party" }) });
  assert.equal(r.result, MISMATCH);
  assert.ok(failed(r).some((c) => c.includes("needed two signers")));
});

test("a later signer rotation does not change an earlier result", async () => {
  const r = await verifyBundle(files(), { horizon: horizon({ ops: "rotated_later" }) });
  assert.equal(r.result, MANIFEST_MATCH, failed(r).join("; "));
  assert.equal(r.signerHistory.length, 4);
});

test("a bundle that relabels the signers is a MISMATCH", async () => {
  const f = files();
  await editJson(f, "bundle.json", (b) => (b.stellar.signers.reviewer = FX.keys.other));
  const r = await verifyBundle(f, { horizon: horizon() });
  assert.equal(r.result, MISMATCH);
});

test("a single-party method fails unless single-party is allowed", async () => {
  const f = files();
  await editJson(f, "bundle.json", (b) => (b.stellar.method = "memo"));
  const strict = await verifyBundle(f, { horizon: horizon() });
  assert.equal(strict.result, MISMATCH);
  const lenient = await verifyBundle(f, { horizon: horizon(), allowSingleParty: true });
  assert.equal(lenient.result, MANIFEST_MATCH, failed(lenient).join("; "));
});

test("a transaction Horizon does not know, without a proof, is a MISMATCH", async () => {
  const f = files();
  await editJson(f, "bundle.json", (b) => delete b.stellar.proof);
  const r = await verifyBundle(f, { horizon: horizon({ status: 404 }) });
  assert.equal(r.result, MISMATCH);
});

test("offline without a proof, nothing is fetched and nothing is claimed", async () => {
  const f = files();
  await editJson(f, "bundle.json", (b) => delete b.stellar.proof);
  const r = await verifyBundle(f);
  assert.equal(r.result, OFFLINE);
  assert.deepEqual(r.requests, []);
});

test("after a Testnet reset, the bundle's proof gives a SIGNED MATCH", async () => {
  const r = await verifyBundle(files("full_bundle"), { horizon: horizon({ status: 404 }) });
  assert.equal(r.result, SIGNED_MATCH, failed(r).join("; "));
  assert.deepEqual(r.signers.map((s) => s.signed), [true, true]);
  assert.ok(r.notes.some((n) => n.includes("does not show the network accepted it")));
});

test("offline, the proof is checked with no network at all", async () => {
  const r = await verifyBundle(files("full_bundle"));
  assert.equal(r.result, SIGNED_MATCH, failed(r).join("; "));
  assert.deepEqual(r.requests, []);
});

test("a proof signed by TALA alone is a MISMATCH", async () => {
  const f = files("full_bundle");
  await editJson(f, "bundle.json", (b) => (b.stellar.proof.envelope_xdr = FX.transactions.tala_only_envelope));
  const r = await verifyBundle(f);
  assert.equal(r.result, MISMATCH);
});

test("a proof whose history lets one party sign alone is a MISMATCH", async () => {
  const f = files("full_bundle");
  await editJson(f, "bundle.json", (b) => (b.stellar.proof.signer_history = FX.operations.single_party));
  const r = await verifyBundle(f);
  assert.equal(r.result, MISMATCH);
  assert.ok(failed(r).some((c) => c.includes("needed two signers")));
});

test("a changed document is a MISMATCH even with a valid proof", async () => {
  const f = files("full_bundle");
  f["documents/d1.pdf"] = enc.encode("%PDF-1.4\nedited");
  const r = await verifyBundle(f);
  assert.equal(r.result, MISMATCH);
});

test("edited metadata no longer matches the proof's commitment", async () => {
  const f = files("full_bundle");
  f["manifest.json"] = enc.encode(dec.decode(f["manifest.json"]).replace("Road", "Bridge"));
  const r = await verifyBundle(f);
  assert.equal(r.result, MISMATCH);
  assert.ok(failed(r).includes("the proof's transaction carries this commitment as its hash memo"));
});

test("an unattested bundle is NOT ATTESTED", async () => {
  const f = files();
  await editJson(f, "bundle.json", (b) => (b.stellar = null));
  const r = await verifyBundle(f, { horizon: horizon() });
  assert.equal(r.result, NOT_ATTESTED);
});

test("every request goes to Horizon and nowhere else", async () => {
  const h = horizon();
  await verifyBundle(files(), { horizon: h });
  assert.ok(h.requests.length >= 2);
  assert.ok(h.requests.every((u) => u.startsWith(`${HORIZON}/`)));
  await assert.rejects(h.get("https://talaapp.ph/api/verify"), /refusing to contact/);
});
