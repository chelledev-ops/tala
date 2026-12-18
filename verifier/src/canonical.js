// TALA evidence package canonicalization v1 (spec/canonicalization/v1.md),
// written independently of TALA's Python code.
//
// JavaScript's JSON.parse cannot tell 50000000 from 50000000.0, but the
// specification gives them different encodings (section 2.5). So this module
// has its own JSON parser that keeps every number's text, and an encoder that
// writes integers as integers and floats the way Python's repr does.
//
// SPDX-License-Identifier: MIT

export const SPEC_VERSION = "1.0.0";
export const SCHEMA = "isla-proof.evidence-package.v1";
export const NETWORK = "stellar-testnet";

/** A JSON number, kept as its source text. */
export class Num {
  constructor(raw) {
    this.raw = raw;
  }
  get isInteger() {
    return !/[.eE]/.test(this.raw);
  }
  get value() {
    return Number(this.raw);
  }
}

// ---------- Parsing ----------

/** Parse JSON text, returning numbers as Num so integer and float stay distinct. */
export function parse(text) {
  let i = 0;
  const ws = () => {
    while (i < text.length && " \t\n\r".includes(text[i])) i++;
  };
  const fail = (what) => {
    throw new SyntaxError(`invalid JSON at ${i}: ${what}`);
  };
  const value = () => {
    ws();
    const c = text[i];
    if (c === "{") return object();
    if (c === "[") return array();
    if (c === '"') return string();
    if (c === "-" || (c >= "0" && c <= "9")) return number();
    for (const [word, v] of [["true", true], ["false", false], ["null", null]]) {
      if (text.startsWith(word, i)) {
        i += word.length;
        return v;
      }
    }
    return fail("unexpected character");
  };
  const object = () => {
    const out = Object.create(null);
    i++;
    ws();
    if (text[i] === "}") {
      i++;
      return out;
    }
    for (;;) {
      ws();
      if (text[i] !== '"') fail("expected a key");
      const key = string();
      if (Object.prototype.hasOwnProperty.call(out, key)) fail(`duplicate key ${key}`);
      ws();
      if (text[i++] !== ":") fail("expected ':'");
      out[key] = value();
      ws();
      const c = text[i++];
      if (c === "}") return out;
      if (c !== ",") fail("expected ',' or '}'");
    }
  };
  const array = () => {
    const out = [];
    i++;
    ws();
    if (text[i] === "]") {
      i++;
      return out;
    }
    for (;;) {
      out.push(value());
      ws();
      const c = text[i++];
      if (c === "]") return out;
      if (c !== ",") fail("expected ',' or ']'");
    }
  };
  const string = () => {
    // Reuse JSON.parse for one string literal: it handles every escape correctly.
    const start = i++;
    while (i < text.length && text[i] !== '"') {
      if (text[i] === "\\") i++;
      else if (text.charCodeAt(i) < 0x20) fail("control character in string");
      i++;
    }
    if (i >= text.length) fail("unterminated string");
    i++;
    return JSON.parse(text.slice(start, i));
  };
  const number = () => {
    const m = /^-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?/.exec(text.slice(i));
    if (!m) fail("bad number");
    i += m[0].length;
    return new Num(m[0]);
  };
  const v = value();
  ws();
  if (i !== text.length) fail("trailing characters");
  return v;
}

// ---------- Encoding ----------

const SHORT_ESCAPES = { '"': '\\"', "\\": "\\\\", "\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r" };

/** Section 2.4. */
export function encodeString(s) {
  let out = '"';
  for (const ch of s) {
    const cp = ch.codePointAt(0);
    if (SHORT_ESCAPES[ch]) out += SHORT_ESCAPES[ch];
    else if (cp < 0x20) out += "\\u" + cp.toString(16).padStart(4, "0");
    else if (cp >= 0xd800 && cp <= 0xdfff) throw new Error("unpaired surrogate in string");
    else out += ch;
  }
  return out + '"';
}

/** A float as Python's repr writes it: shortest round-trip digits (section 2.5). */
export function pythonFloatRepr(x) {
  if (!Number.isFinite(x)) throw new Error("NaN and infinities are not allowed");
  if (x === 0) return Object.is(x, -0) ? "-0.0" : "0.0";
  const sign = x < 0 ? "-" : "";
  // toExponential() with no argument gives the shortest digits that round-trip.
  const [mant, exp] = Math.abs(x).toExponential().split("e");
  const digits = mant.replace(".", "");
  const decpt = Number(exp) + 1; // value = 0.<digits> × 10^decpt
  if (decpt <= -4 || decpt > 16) {
    const e = decpt - 1;
    const m = digits.length > 1 ? `${digits[0]}.${digits.slice(1)}` : digits;
    return `${sign}${m}e${e < 0 ? "-" : "+"}${String(Math.abs(e)).padStart(2, "0")}`;
  }
  if (decpt <= 0) return `${sign}0.${"0".repeat(-decpt)}${digits}`;
  if (decpt >= digits.length) return `${sign}${digits}${"0".repeat(decpt - digits.length)}.0`;
  return `${sign}${digits.slice(0, decpt)}.${digits.slice(decpt)}`;
}

/** Section 2.5, for a parsed Num or a JavaScript integer. */
export function encodeNumber(n) {
  if (n instanceof Num) {
    if (n.isInteger) return BigInt(n.raw).toString();
    return pythonFloatRepr(n.value);
  }
  if (Number.isSafeInteger(n)) return String(n);
  throw new Error(`cannot encode ${n} as a v1 number; parse it as a Num`);
}

/** Compare two strings by Unicode code point (section 2.2), not UTF-16 unit. */
export function compareCodePoints(a, b) {
  const x = Array.from(a, (c) => c.codePointAt(0));
  const y = Array.from(b, (c) => c.codePointAt(0));
  for (let k = 0; k < Math.min(x.length, y.length); k++) {
    if (x[k] !== y[k]) return x[k] - y[k];
  }
  return x.length - y.length;
}

/** Sections 2.1 to 2.6. */
export function encode(value) {
  if (value === null) return "null";
  if (value === true) return "true";
  if (value === false) return "false";
  if (value instanceof Num || typeof value === "number") return encodeNumber(value);
  if (typeof value === "string") return encodeString(value);
  if (Array.isArray(value)) return "[" + value.map(encode).join(",") + "]";
  if (typeof value === "object") {
    const keys = Object.keys(value).sort(compareCodePoints);
    return "{" + keys.map((k) => encodeString(k) + ":" + encode(value[k])).join(",") + "}";
  }
  throw new TypeError(`cannot encode ${typeof value}`);
}

/** Section 2.7: the canonical JSON as UTF-8 bytes. */
export function canonicalBytes(payload) {
  return new TextEncoder().encode(encode(payload));
}

// ---------- Payload ----------

/** Section 3, from records shaped like the test vectors' input. */
export function buildPayload(project, milestone, documents) {
  const docs = documents.map((d) => ({
    document_id: d.id,
    name: d.name,
    document_type: d.document_type,
    sha256: d.sha256,
    uploaded_date: d.uploaded_date,
    status: d.status,
  }));
  docs.sort((a, b) => compareCodePoints(a.document_id, b.document_id));
  return {
    schema: SCHEMA,
    network: NETWORK,
    project: {
      project_id: project.id,
      project_code: project.project_code,
      name: project.name,
      lgu: project.lgu_name,
    },
    milestone:
      milestone == null
        ? null
        : {
            milestone_id: milestone.id,
            event: milestone.event,
            title: milestone.title,
            date: milestone.date,
            responsible_office: milestone.responsible_office,
            amount: milestone.amount === undefined ? null : milestone.amount,
            status: milestone.status,
            approval_status: milestone.verification_status === undefined ? null : milestone.verification_status,
          },
    documents: docs,
    document_count: docs.length,
  };
}

/** Section 4: lowercase hex SHA-256. `sha256` is an async (Uint8Array) => hex function. */
export async function commitment(payload, sha256) {
  return sha256(canonicalBytes(payload));
}
