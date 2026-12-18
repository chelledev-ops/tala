// Print the JavaScript implementation's canonical JSON and commitment for each
// vector file given, as JSON lines, without reading the expected values.
// Used by e2e/cross_impl.py.   node verifier/tools/vectors.mjs spec/canonicalization/vectors/v1/*.json
// SPDX-License-Identifier: MIT
import { readFileSync } from "node:fs";
import { buildPayload, canonicalBytes, encode, parse } from "../src/canonical.js";
import { sha256 } from "../src/crypto.js";

for (const path of process.argv.slice(2)) {
  const v = parse(readFileSync(path, "utf8"));
  const { project, milestone, documents } = v.input;
  const payload = buildPayload(project, milestone ?? null, documents);
  console.log(JSON.stringify({ name: v.name, canonical: encode(payload), commitment: await sha256(canonicalBytes(payload)) }));
}
