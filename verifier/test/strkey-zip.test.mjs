import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { decodeAccount, decodeContract, encodeAccount, isAccount } from "../src/strkey.js";
import { readZip, safePath } from "../src/zip.js";

test("account strkeys round-trip and are checksummed", () => {
  const key = new Uint8Array(32).map((_, k) => k);
  const g = encodeAccount(key);
  assert.match(g, /^G[A-Z2-7]{55}$/);
  assert.deepEqual(decodeAccount(g), key);
  const broken = g.slice(0, 10) + (g[10] === "A" ? "B" : "A") + g.slice(11);
  assert.equal(isAccount(broken), false);
  assert.throws(() => decodeContract(g));
});

test("a known contract ID decodes", () => {
  // The all-zero contract hash, as the Stellar SDK encodes it.
  assert.deepEqual(decodeContract("CAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABSC4"), new Uint8Array(32));
  const counting = new Uint8Array(32).map((_, k) => k);
  assert.deepEqual(decodeContract("CAAACAQDAQCQMBYIBEFAWDANBYHRAEISCMKBKFQXDAMRUGY4DUPB6N4O"), counting);
});

test("unsafe paths are refused", () => {
  for (const p of ["../x", "/etc/passwd", "a\\b", "C:x", "a/../../b", ""]) assert.equal(safePath(p), false, p);
  assert.equal(safePath("documents/d1.pdf"), true);
});

test("a deflated ZIP written by Python reads back, root folder stripped", async () => {
  const dir = mkdtempSync(join(tmpdir(), "tala-zip-"));
  const out = join(dir, "b.zip");
  const script = [
    "import sys, zipfile",
    "with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:",
    "    z.writestr('tala-bundle-X/manifest.json', '{}' * 500)",
    "    z.writestr('tala-bundle-X/documents/d1.txt', 'hello')",
    "    z.writestr(zipfile.ZipInfo('tala-bundle-X/stored.bin'), bytes(range(256)))",
  ].join("\n");
  const python = process.platform === "win32" ? "python" : "python3";
  execFileSync(python, ["-c", script, out]);
  const files = await readZip(readFileSync(out));
  assert.deepEqual(Object.keys(files).sort(), ["documents/d1.txt", "manifest.json", "stored.bin"]);
  assert.equal(new TextDecoder().decode(files["documents/d1.txt"]), "hello");
  assert.equal(files["manifest.json"].length, 1000);
  assert.equal(files["stored.bin"][255], 255);
});

test("the published example bundle's folder can be zipped and read", async () => {
  const example = fileURLToPath(new URL("../../spec/bundle/example/", import.meta.url));
  const dir = mkdtempSync(join(tmpdir(), "tala-zip-"));
  const out = join(dir, "example.zip");
  const python = process.platform === "win32" ? "python" : "python3";
  execFileSync(python, ["-c", "import shutil,sys; shutil.make_archive(sys.argv[1][:-4], 'zip', sys.argv[2])", out, example]);
  const files = await readZip(readFileSync(out));
  assert.ok(files["README.md"] || files["tala-bundle-PKG-EXAMPLE-001/manifest.json"]);
});

test("garbage is not a ZIP", async () => {
  await assert.rejects(readZip(new TextEncoder().encode("not a zip")), /not a ZIP/);
});
