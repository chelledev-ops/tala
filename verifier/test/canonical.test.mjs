// Every published test vector must give the expected canonical JSON and commitment.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { buildPayload, canonicalBytes, encode, parse, pythonFloatRepr } from "../src/canonical.js";
import { sha256 } from "../src/crypto.js";

const VECTORS = fileURLToPath(new URL("../../spec/canonicalization/vectors/v1/", import.meta.url));
const files = readdirSync(VECTORS).filter((f) => f.endsWith(".json")).sort();

test("there are published vectors to check", () => {
  assert.ok(files.length >= 16);
});

for (const file of files) {
  test(`vector ${file}`, async () => {
    const v = parse(readFileSync(join(VECTORS, file), "utf8"));
    const { project, milestone, documents } = v.input;
    const payload = buildPayload(project, milestone ?? null, documents);
    assert.equal(encode(payload), v.canonical);
    assert.equal(await sha256(canonicalBytes(payload)), v.canonical_sha256);
  });
}

test("floats are written as Python's repr writes them", () => {
  const cases = [
    [0.5, "0.5"], [1234.56, "1234.56"], [1e-7, "1e-07"], [1e16, "1e+16"], [1e15, "1000000000000000.0"],
    [50000000, "50000000.0"], [0.0001, "0.0001"], [0.00001, "1e-05"], [-2.5, "-2.5"], [-0, "-0.0"],
    [1.7976931348623157e308, "1.7976931348623157e+308"], [123456789012345680, "1.2345678901234568e+17"],
  ];
  for (const [x, want] of cases) assert.equal(pythonFloatRepr(x), want, String(x));
});

test("an integer and an integral float encode differently", () => {
  assert.equal(encode(parse("[50000000, 50000000.0, 1e2, -0]")), "[50000000,50000000.0,100.0,0]");
});

test("integers beyond 2^53 keep every digit", () => {
  assert.equal(encode(parse("123456789012345678901234567890")), "123456789012345678901234567890");
});

test("keys sort by code point, not UTF-16 unit", () => {
  // U+FF61 sorts before U+1F600 by code point, after it by UTF-16 unit.
  assert.equal(encode(parse('{"\u{1F600}":1,"\uFF61":2}')), '{"\uFF61":2,"\u{1F600}":1}');
});

test("only the specified characters are escaped", () => {
  assert.equal(encode("a\"\\\b\t\n\f\r\u001b\u007f/\u2028ñ"), '"a\\"\\\\\\b\\t\\n\\f\\r\\u001b\u007f/\u2028ñ"');
});

test("unpaired surrogates and duplicate keys are refused", () => {
  assert.throws(() => encode("\uD800"));
  assert.throws(() => parse('{"a":1,"a":2}'));
});
