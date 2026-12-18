// SHA-256 and Ed25519 through WebCrypto, which both Node.js (20+) and current
// browsers provide, so the command line and the web page run the same code.
//
// SPDX-License-Identifier: MIT

const subtle = globalThis.crypto?.subtle;

export function toHex(bytes) {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export function fromHex(hex) {
  if (!/^([0-9a-fA-F]{2})*$/.test(hex)) throw new Error("not hex");
  const out = new Uint8Array(hex.length / 2);
  for (let k = 0; k < out.length; k++) out[k] = parseInt(hex.slice(2 * k, 2 * k + 2), 16);
  return out;
}

export function fromBase64(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let k = 0; k < bin.length; k++) out[k] = bin.charCodeAt(k);
  return out;
}

export async function sha256(bytes) {
  return toHex(new Uint8Array(await subtle.digest("SHA-256", bytes)));
}

export async function sha256Bytes(bytes) {
  return new Uint8Array(await subtle.digest("SHA-256", bytes));
}

/** Verify an Ed25519 signature by a raw 32-byte public key. */
export async function ed25519Verify(publicKey, message, signature) {
  try {
    const key = await subtle.importKey("raw", publicKey, { name: "Ed25519" }, false, ["verify"]);
    return await subtle.verify({ name: "Ed25519" }, key, signature, message);
  } catch {
    return false;
  }
}
