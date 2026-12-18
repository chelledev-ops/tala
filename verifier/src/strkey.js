// Stellar strkeys (G... accounts, C... contracts): base32 with a version byte
// and a CRC16-XModem checksum.
//
// SPDX-License-Identifier: MIT

const ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
const VERSION = { account: 6 << 3, contract: 2 << 3 };

function base32Decode(text) {
  let bits = 0;
  let value = 0;
  const out = [];
  for (const ch of text) {
    const idx = ALPHABET.indexOf(ch);
    if (idx < 0) throw new Error("not base32");
    value = (value << 5) | idx;
    bits += 5;
    if (bits >= 8) {
      out.push((value >>> (bits - 8)) & 0xff);
      bits -= 8;
    }
  }
  return Uint8Array.from(out);
}

function base32Encode(bytes) {
  let bits = 0;
  let value = 0;
  let out = "";
  for (const b of bytes) {
    value = (value << 8) | b;
    bits += 8;
    while (bits >= 5) {
      out += ALPHABET[(value >>> (bits - 5)) & 31];
      bits -= 5;
    }
  }
  if (bits > 0) out += ALPHABET[(value << (5 - bits)) & 31];
  return out;
}

function crc16(bytes) {
  let crc = 0;
  for (const b of bytes) {
    crc ^= b << 8;
    for (let k = 0; k < 8; k++) crc = crc & 0x8000 ? ((crc << 1) ^ 0x1021) & 0xffff : (crc << 1) & 0xffff;
  }
  return crc;
}

function decode(kind, strkey) {
  if (typeof strkey !== "string" || strkey.length !== 56) throw new Error(`not a ${kind} strkey`);
  const raw = base32Decode(strkey);
  if (raw.length !== 35 || raw[0] !== VERSION[kind]) throw new Error(`not a ${kind} strkey`);
  const crc = crc16(raw.subarray(0, 33));
  if (raw[33] !== (crc & 0xff) || raw[34] !== crc >> 8) throw new Error(`bad ${kind} strkey checksum`);
  return raw.slice(1, 33);
}

function encode(kind, key) {
  const body = new Uint8Array(33);
  body[0] = VERSION[kind];
  body.set(key, 1);
  const crc = crc16(body);
  return base32Encode(Uint8Array.from([...body, crc & 0xff, crc >> 8]));
}

/** The raw 32-byte Ed25519 public key of a G... account. */
export const decodeAccount = (s) => decode("account", s);
/** The raw 32-byte hash inside a C... contract ID. */
export const decodeContract = (s) => decode("contract", s);
export const encodeAccount = (key) => encode("account", key);

export function isAccount(s) {
  try {
    decodeAccount(s);
    return true;
  } catch {
    return false;
  }
}
