// Verify a TALA evidence bundle: recompute the commitment locally, then read
// the attestation from Horizon. Results follow spec/attestation/two-party-v1.md §5.
//
// SPDX-License-Identifier: MIT

import { encode, parse, SCHEMA } from "./canonical.js";
import { fromBase64, fromHex, sha256, toHex } from "./crypto.js";
import { decodeAccount, isAccount } from "./strkey.js";
import {
  checkSignatures,
  hasCommitmentData,
  hasHashMemo,
  signersAt,
  sorobanCall,
  sourceKey,
  splitEnvelope,
  TESTNET_PASSPHRASE,
  transactionHash,
} from "./stellar.js";

export const FULL_MATCH = "FULL MATCH";
export const MANIFEST_MATCH = "MANIFEST MATCH";
export const MISMATCH = "MISMATCH";
export const NOT_ATTESTED = "NOT ATTESTED";
export const OFFLINE = "OFFLINE CHECKS ONLY";
export const SIGNED_MATCH = "SIGNED MATCH";

export const DOC_VERIFIED = "verified";
export const DOC_NOT_PROVIDED = "not provided";
export const DOC_MISMATCH = "mismatch";
export const DOC_NOT_IN_MANIFEST = "not in manifest";

const decoder = new TextDecoder("utf-8", { fatal: true });

function parseChecksums(text) {
  const out = {};
  for (const line of text.split("\n")) {
    if (!line.trim()) continue;
    const at = line.indexOf("  ");
    if (at < 0) throw new Error(`malformed SHA256SUMS line: ${line}`);
    out[line.slice(at + 2)] = line.slice(0, at).toLowerCase();
  }
  return out;
}

/**
 * Verify a bundle given as {relative path: Uint8Array}.
 *
 * options.horizon         a client from createHorizon(); omit for offline checks only
 * options.allowSinglePart  accept memo or Soroban attestations signed by one party (older bundles)
 */
export async function verifyBundle(files, options = {}) {
  const checks = [];
  const notes = [];
  const check = (ok, message) => {
    checks.push({ ok: Boolean(ok), check: message });
    return Boolean(ok);
  };
  const out = { checks, notes, documents: [], commitment: null, stellar: null, signers: null, signerHistory: [] };
  const finish = (result) => ({ ...out, result, requests: options.horizon ? [...options.horizon.requests] : [] });

  for (const name of ["bundle.json", "manifest.json"]) {
    if (!check(name in files, `${name} is present`)) return finish(MISMATCH);
  }
  let index;
  try {
    index = JSON.parse(decoder.decode(files["bundle.json"]));
  } catch (e) {
    check(false, `bundle.json is valid JSON (${e.message})`);
    return finish(MISMATCH);
  }

  // The manifest: canonical, and its SHA-256 is the commitment.
  const manifestBytes = files["manifest.json"];
  let manifest;
  try {
    manifest = parse(decoder.decode(manifestBytes));
  } catch (e) {
    check(false, `manifest.json is valid JSON (${e.message})`);
    return finish(MISMATCH);
  }
  check(encode(manifest) === decoder.decode(manifestBytes), "manifest.json is in canonical form (spec §2)");
  check(manifest.schema === SCHEMA, `manifest schema is ${SCHEMA}`);
  const commitment = await sha256(manifestBytes);
  out.commitment = commitment;

  // SHA256SUMS: what the exporter wrote. A missing document file is not a failure here.
  const docPaths = new Set();
  const listed = new Map((index.documents ?? []).map((d) => [d.document_id, d]));
  const committed = Array.isArray(manifest.documents) ? manifest.documents : [];
  for (const doc of committed) {
    const path = listed.get(doc.document_id)?.file?.path;
    if (path) docPaths.add(path);
  }
  if ("SHA256SUMS" in files) {
    let sums = {};
    try {
      sums = parseChecksums(decoder.decode(files.SHA256SUMS));
    } catch (e) {
      check(false, e.message);
    }
    for (const [path, digest] of Object.entries(sums).sort()) {
      if (!(path in files)) {
        if (!docPaths.has(path)) notes.push(`${path} is listed in SHA256SUMS but not provided`);
        continue;
      }
      check((await sha256(files[path])) === digest, `${path} matches SHA256SUMS`);
    }
  } else {
    notes.push("No SHA256SUMS: checking the manifest and any document files provided.");
  }

  // Each document: verified, not provided, or mismatch.
  const committedIds = new Set(committed.map((d) => d.document_id));
  check(
    typeof manifest.document_count === "object" && manifest.document_count?.isInteger && Number(manifest.document_count.raw) === committed.length,
    "document_count matches the documents",
  );
  for (const doc of committed) {
    const path = listed.get(doc.document_id)?.file?.path;
    const entry = { document_id: doc.document_id, name: doc.name, sha256: doc.sha256 };
    if (path && path in files) {
      const digest = await sha256(files[path]);
      entry.status = digest === doc.sha256 ? DOC_VERIFIED : DOC_MISMATCH;
      entry.file = path;
      check(entry.status === DOC_VERIFIED, `${doc.name}: file matches the digest committed in the manifest`);
    } else {
      entry.status = DOC_NOT_PROVIDED;
      notes.push(`${doc.name} (${doc.document_id}): hash recorded, file not checked`);
    }
    out.documents.push(entry);
  }
  // A document file that the manifest does not commit to was not attested.
  for (const path of Object.keys(files).sort()) {
    if (!path.startsWith("documents/") || docPaths.has(path)) continue;
    const id = path.slice("documents/".length).replace(/\.[^.]*$/, "");
    if (committedIds.has(id)) continue;
    out.documents.push({ document_id: id, name: path, status: DOC_NOT_IN_MANIFEST, file: path });
    check(false, `${path} is not part of the attested package`);
  }

  const stellar = index.stellar;
  if (!stellar) {
    notes.push("The bundle names no Stellar transaction: there is no commitment to compare with.");
    return finish(checks.every((c) => c.ok) ? NOT_ATTESTED : MISMATCH);
  }
  out.stellar = { method: stellar.method, tx_hash: stellar.tx_hash, ledger: stellar.ledger, account: stellar.account ?? null };
  if (stellar.commitment && stellar.commitment.toLowerCase() !== commitment) {
    notes.push("bundle.json records a different commitment from the manifest's SHA-256; Stellar decides.");
  }
  if (!options.horizon) {
    if (stellar.method === "two_party" && stellar.proof) {
      notes.push("Offline: checking the bundle's attestation proof instead of the ledger.");
      await checkProof(stellar, commitment, check, notes, out);
      return finish(checks.every((c) => c.ok) ? SIGNED_MATCH : MISMATCH);
    }
    notes.push("Offline: the commitment was not compared with Stellar.");
    return finish(checks.every((c) => c.ok) ? OFFLINE : MISMATCH);
  }

  const fromProof = await checkStellar(stellar, commitment, options, check, notes, out);

  if (!checks.every((c) => c.ok)) return finish(MISMATCH);
  if (fromProof) return finish(SIGNED_MATCH);
  const complete = out.documents.every((d) => d.status === DOC_VERIFIED);
  return finish(complete ? FULL_MATCH : MANIFEST_MATCH);
}

async function checkStellar(stellar, commitment, options, check, notes, out) {
  const horizon = options.horizon;
  const txHash = String(stellar.tx_hash || "").toLowerCase();
  if (!check(/^[0-9a-f]{64}$/.test(txHash), "the Stellar transaction hash is well formed")) return false;
  if (stellar.network_passphrase && stellar.network_passphrase !== TESTNET_PASSPHRASE) {
    check(false, "the attestation is on Stellar Testnet");
    return false;
  }
  let tx;
  try {
    tx = await horizon.transaction(txHash);
  } catch (e) {
    if (e.status === 404 && stellar.method === "two_party" && stellar.proof) {
      notes.push(`${horizon.base} has no record of transaction ${txHash.slice(0, 12)}… (for example after a Testnet reset); ` +
        "checking the bundle's attestation proof instead. This does not show the network accepted it.");
      await checkProof(stellar, commitment, check, notes, out);
      return true;
    }
    check(false, `transaction ${txHash.slice(0, 12)}… was found on ${horizon.base} (${e.message})`);
    return false;
  }
  check(true, `transaction ${txHash.slice(0, 12)}… was found on ${horizon.base}`);
  check(tx.successful === true, "the transaction succeeded");
  if (stellar.ledger != null) check(tx.ledger === stellar.ledger, `the transaction is in ledger ${stellar.ledger}`);
  out.stellar.ledger = tx.ledger;
  out.stellar.created_at = tx.created_at;
  out.stellar.source_account = tx.source_account;

  const raw = fromHex(commitment);
  const envelope = fromBase64(tx.envelope_xdr || "");
  let parts;
  try {
    parts = splitEnvelope(envelope);
  } catch (e) {
    check(false, `the transaction envelope can be read (${e.message})`);
    return false;
  }
  if (stellar.proof?.envelope_xdr && stellar.proof.envelope_xdr !== tx.envelope_xdr) {
    notes.push("The bundle's attestation proof differs from the envelope on the ledger; the ledger was used.");
  }
  check((await transactionHash(parts.tx)) === txHash, "the envelope hashes to the transaction hash");

  if (stellar.method === "soroban") {
    const call = sorobanCall(envelope, raw, stellar.contract_id || "");
    check(call.passed, "the transaction passed this commitment to the attestation contract");
    check(call.contract, `the transaction called contract ${stellar.contract_id}`);
  } else {
    check(hasHashMemo(parts.tx, raw), "the transaction's hash memo is this commitment");
    const memo = tx.memo_type === "hash" && tx.memo ? toHex(fromBase64(tx.memo)) : null;
    check(memo === commitment, "Horizon reports the same hash memo");
  }

  if (stellar.method !== "two_party") {
    const msg = `the commitment was recorded by one party only (method ${stellar.method || "memo"})`;
    if (options.allowSingleParty) notes.push(`${msg}; accepted because single-party attestations were allowed`);
    else check(false, `two parties signed the attestation: ${msg}`);
    return false;
  }

  // Two-party: the account, both signatures, and the signer set at that ledger.
  const account = stellar.account;
  if (!check(isAccount(account), "the bundle names a valid attestation account")) return false;
  const source = sourceKey(parts.tx);
  check(source && toHex(source) === toHex(decodeAccount(account)), "the transaction was sent from the attestation account");
  check(hasCommitmentData(parts.tx, raw), "the transaction's manage_data entry is this commitment");

  let operations;
  try {
    operations = await horizon.accountOperations(account);
  } catch (e) {
    check(false, `the attestation account's history was read from Horizon (${e.message})`);
    return false;
  }
  const config = signersAt(account, operations, tx.paging_token);
  out.signerHistory = config.changes;
  if (!config.created) notes.push("The account's creation is not in Horizon's history; the signer set may be incomplete.");
  const sigs = await checkSignatures(account, config, parts.signatures, txHash);
  check(sigs.twoParty, `at ledger ${tx.ledger} the account needed two signers (master weight ${config.master}, threshold ${sigs.threshold})`);
  check(sigs.allSigned, "every required signer signed");
  check(sigs.total >= sigs.threshold && sigs.threshold > 0, `the valid signatures reach the threshold (${sigs.total} of ${sigs.threshold})`);

  const expected = stellar.signers || {};
  const labels = Object.fromEntries(Object.entries(expected).map(([role, key]) => [key, role]));
  check(
    Object.keys(expected).length === 2 && sigs.weighted.length === 2 && sigs.weighted.every((k) => labels[k]),
    "the bundle's TALA and reviewer keys are the account's signers at that ledger",
  );
  out.signers = sigs.weighted.map((key) => ({
    key,
    role: labels[key] || "unknown",
    weight: sigs.weights[key],
    signed: sigs.valid.includes(key),
  }));
  return false;
}

/** Two-party checks from the bundle's proof alone (two-party-v1 §6), when the ledger has no record. */
async function checkProof(stellar, commitment, check, notes, out) {
  const proof = stellar.proof;
  const txHash = String(stellar.tx_hash || "").toLowerCase();
  const raw = fromHex(commitment);
  let parts;
  try {
    parts = splitEnvelope(fromBase64(proof.envelope_xdr || ""));
  } catch (e) {
    check(false, `the proof's transaction envelope can be read (${e.message})`);
    return;
  }
  check((await transactionHash(parts.tx)) === txHash, "the proof's envelope hashes to the bundle's transaction hash");
  check(hasHashMemo(parts.tx, raw), "the proof's transaction carries this commitment as its hash memo");
  check(hasCommitmentData(parts.tx, raw), "the proof's manage_data entry is this commitment");
  const account = stellar.account;
  if (!check(isAccount(account), "the bundle names a valid attestation account")) return;
  const source = sourceKey(parts.tx);
  check(source && toHex(source) === toHex(decodeAccount(account)), "the proof's transaction was sent from the attestation account");
  if (!check(Array.isArray(proof.signer_history) && proof.signer_history.length > 0, "the proof includes the account's signer history")) return;
  // The history was cut at the transaction when it was recorded, so apply all of it.
  const config = signersAt(account, proof.signer_history, (1n << 63n).toString());
  out.signerHistory = config.changes;
  const sigs = await checkSignatures(account, config, parts.signatures, txHash);
  check(sigs.twoParty, `the recorded signer set needed two signers (master weight ${config.master}, threshold ${sigs.threshold})`);
  check(sigs.allSigned, "every required signer signed");
  const expected = stellar.signers || {};
  const labels = Object.fromEntries(Object.entries(expected).map(([role, key]) => [key, role]));
  check(Object.keys(expected).length === 2 && sigs.weighted.length === 2 && sigs.weighted.every((k) => labels[k]),
    "the bundle's TALA and reviewer keys are the recorded signers");
  out.signers = sigs.weighted.map((key) => ({ key, role: labels[key] || "unknown", weight: sigs.weights[key], signed: sigs.valid.includes(key) }));
  out.stellar.proof_captured_at = proof.captured_at ?? null;
  notes.push(`Signer history recorded by TALA at ${proof.captured_at ?? "an unknown time"} from ${proof.horizon ?? "an unknown Horizon server"}; ` +
    "confirm the two keys independently.");
}
