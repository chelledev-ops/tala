// Read a TALA attestation straight from a public Horizon server and check it:
// the transaction envelope, its signatures, and the attestation account's
// signers and thresholds as they were at that transaction's ledger.
// See spec/attestation/two-party-v1.md section 4.
//
// SPDX-License-Identifier: MIT

import { ed25519Verify, fromBase64, fromHex, sha256Bytes, toHex } from "./crypto.js";
import { decodeAccount, decodeContract } from "./strkey.js";

export const TESTNET_PASSPHRASE = "Test SDF Network ; September 2015";
export const DEFAULT_HORIZON = "https://horizon-testnet.stellar.org";
export const DATA_KEY = "isla_evidence_sha256";

const ENVELOPE_TYPE_TX = 2;

/**
 * A Horizon client that records every request and refuses to contact any
 * host but the Horizon server it was given. That refusal is what guarantees
 * the verifier sends nothing to TALA.
 */
export function createHorizon(base = DEFAULT_HORIZON, fetchImpl = globalThis.fetch) {
  const root = new URL(base);
  const requests = [];
  async function get(url) {
    const target = new URL(url, root);
    if (target.origin !== root.origin) throw new Error(`refusing to contact ${target.origin}: not the Horizon server`);
    requests.push(target.href);
    const res = await fetchImpl(target.href, { headers: { Accept: "application/json" } });
    if (!res.ok) {
      const err = new Error(`Horizon answered ${res.status} for ${target.pathname}`);
      err.status = res.status;
      throw err;
    }
    return res.json();
  }
  async function all(path) {
    const out = [];
    let url = new URL(path, root).href;
    for (let page = 0; page < 50 && url; page++) {
      const body = await get(url);
      const records = body?._embedded?.records ?? [];
      out.push(...records);
      url = records.length ? body?._links?.next?.href : null;
    }
    return out;
  }
  return {
    base: root.origin,
    requests,
    get,
    transaction: (hash) => get(`/transactions/${hash}`),
    accountOperations: (account) => all(`/accounts/${account}/operations?order=asc&limit=200`),
  };
}

const u32 = (b, o) => ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;

function indexOf(haystack, needle) {
  outer: for (let i = 0; i + needle.length <= haystack.length; i++) {
    for (let j = 0; j < needle.length; j++) if (haystack[i + j] !== needle[j]) continue outer;
    return i;
  }
  return -1;
}

const concat = (...parts) => {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let o = 0;
  for (const p of parts) {
    out.set(p, o);
    o += p.length;
  }
  return out;
};

const be32 = (n) => Uint8Array.of(n >>> 24, (n >>> 16) & 255, (n >>> 8) & 255, n & 255);

/**
 * Split a v1 transaction envelope into the transaction XDR and its signatures.
 * Signatures sit at the end: a count, then (4-byte hint, 4-byte length 64, 64 bytes) each.
 */
export function splitEnvelope(envelope) {
  if (u32(envelope, 0) !== ENVELOPE_TYPE_TX) throw new Error("not a v1 transaction envelope");
  for (let n = 0; n <= 20; n++) {
    const at = envelope.length - 4 - 72 * n;
    if (at < 4 || u32(envelope, at) !== n) continue;
    const signatures = [];
    let ok = true;
    for (let k = 0; k < n; k++) {
      const o = at + 4 + 72 * k;
      if (u32(envelope, o + 4) !== 64) {
        ok = false;
        break;
      }
      signatures.push({ hint: envelope.slice(o, o + 4), signature: envelope.slice(o + 8, o + 72) });
    }
    if (ok) return { tx: envelope.slice(4, at), signatures };
  }
  throw new Error("cannot find the envelope's signatures");
}

/** The transaction hash: SHA-256(network id ‖ ENVELOPE_TYPE_TX ‖ transaction XDR). */
export async function transactionHash(txXdr, passphrase = TESTNET_PASSPHRASE) {
  const networkId = await sha256Bytes(new TextEncoder().encode(passphrase));
  return toHex(await sha256Bytes(concat(networkId, be32(ENVELOPE_TYPE_TX), txXdr)));
}

/** The transaction's source account key (MuxedAccount of type ed25519), or null. */
export function sourceKey(txXdr) {
  return u32(txXdr, 0) === 0 ? txXdr.slice(4, 36) : null;
}

/** Whether the transaction XDR carries a hash memo of exactly these 32 bytes. */
export const hasHashMemo = (txXdr, raw) => indexOf(txXdr, concat(be32(3), raw)) >= 0;

/** Whether it carries manage_data isla_evidence_sha256 = these 32 bytes. */
export function hasCommitmentData(txXdr, raw) {
  const name = new TextEncoder().encode(DATA_KEY);
  const pad = (4 - (name.length % 4)) % 4;
  const op = concat(be32(10), be32(name.length), name, new Uint8Array(pad), be32(1), be32(32), raw);
  return indexOf(txXdr, op) >= 0;
}

/** For Soroban attestations: the call passed these 32 bytes and named this contract. */
export function sorobanCall(envelope, raw, contractId) {
  const passed = indexOf(envelope, concat(be32(13), be32(32), raw)) >= 0;
  let contract = false;
  try {
    contract = indexOf(envelope, decodeContract(contractId)) >= 0;
  } catch {
    contract = false;
  }
  return { passed, contract };
}

/** TOIDs compare as 64-bit integers. */
const before = (a, b) => BigInt(a) < BigInt(b);

/**
 * Rebuild the account's signers and thresholds just before the transaction
 * with paging token `txToken`, from its create_account and set_options
 * operations. Returns the configuration and the list of changes applied.
 */
export function signersAt(account, operations, txToken) {
  const state = { master: 1, thresholds: { low: 0, med: 0, high: 0 }, signers: {} };
  const changes = [];
  let created = false;
  for (const op of operations) {
    if (!before(op.paging_token, txToken)) break;
    if (op.type === "create_account" && op.account === account) {
      created = true;
      changes.push({ tx: op.transaction_hash, ledger_time: op.created_at, change: "account created" });
    }
    if (op.type !== "set_options" || op.source_account !== account) continue;
    const parts = [];
    if (op.master_key_weight !== undefined) {
      state.master = op.master_key_weight;
      parts.push(`master weight ${op.master_key_weight}`);
    }
    for (const [field, key] of [["low_threshold", "low"], ["med_threshold", "med"], ["high_threshold", "high"]]) {
      if (op[field] !== undefined) {
        state.thresholds[key] = op[field];
        parts.push(`${key} threshold ${op[field]}`);
      }
    }
    if (op.signer_key) {
      if (op.signer_weight > 0) state.signers[op.signer_key] = op.signer_weight;
      else delete state.signers[op.signer_key];
      parts.push(`signer ${op.signer_key} weight ${op.signer_weight}`);
    }
    changes.push({ tx: op.transaction_hash, ledger_time: op.created_at, change: parts.join(", ") });
  }
  return { created, ...state, changes };
}

/**
 * Check the envelope's signatures against the configuration in force.
 * Returns which keys signed validly and whether both parties were required.
 */
export async function checkSignatures(account, config, signatures, txHashHex) {
  const message = fromHex(txHashHex);
  const weights = { ...config.signers };
  if (config.master > 0) weights[account] = config.master;
  const valid = new Set();
  for (const sig of signatures) {
    for (const key of Object.keys(weights)) {
      if (valid.has(key)) continue;
      let raw;
      try {
        raw = decodeAccount(key);
      } catch {
        continue; // pre-auth tx or hash-x signers carry no Ed25519 key
      }
      if (toHex(raw.slice(28)) !== toHex(sig.hint)) continue;
      if (await ed25519Verify(raw, message, sig.signature)) valid.add(key);
    }
  }
  const weighted = Object.keys(weights).filter((k) => weights[k] > 0);
  const total = [...valid].reduce((n, k) => n + weights[k], 0);
  const threshold = config.thresholds.med;
  // Two-party: two distinct keys, each weight below the threshold, together reaching it.
  const twoParty =
    config.master === 0 &&
    weighted.length === 2 &&
    weighted.every((k) => weights[k] < threshold) &&
    weighted.reduce((n, k) => n + weights[k], 0) >= threshold;
  return {
    valid: [...valid],
    weighted,
    weights,
    total,
    threshold,
    twoParty,
    allSigned: weighted.every((k) => valid.has(k)),
  };
}

export { fromBase64 };
