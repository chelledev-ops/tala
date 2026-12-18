// Read a ZIP file (stored or deflated entries) into {relative path: bytes}.
// Inflating uses DecompressionStream, which Node.js 18+ and browsers provide.
//
// SPDX-License-Identifier: MIT

const u16 = (b, o) => b[o] | (b[o + 1] << 8);
const u32 = (b, o) => (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0;

/** A relative path that stays inside the bundle (as bundle_verify.safe_path). */
export function safePath(path) {
  if (!path || path.startsWith("/") || path.includes("\\") || path.includes(":")) return false;
  return !path.split("/").includes("..");
}

async function inflateRaw(data) {
  const stream = new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

/** Parse a ZIP. A single top-level folder (tala-bundle-…/) is stripped from every path. */
export async function readZip(bytes) {
  const b = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  let eocd = -1;
  for (let o = b.length - 22; o >= Math.max(0, b.length - 22 - 0xffff); o--) {
    if (u32(b, o) === 0x06054b50) {
      eocd = o;
      break;
    }
  }
  if (eocd < 0) throw new Error("not a ZIP file");
  const count = u16(b, eocd + 10);
  let p = u32(b, eocd + 16);
  const entries = [];
  for (let k = 0; k < count; k++) {
    if (u32(b, p) !== 0x02014b50) throw new Error("bad ZIP central directory");
    const method = u16(b, p + 10);
    const compressed = u32(b, p + 20);
    const nameLen = u16(b, p + 28);
    const extraLen = u16(b, p + 30);
    const commentLen = u16(b, p + 32);
    const local = u32(b, p + 42);
    const name = new TextDecoder().decode(b.subarray(p + 46, p + 46 + nameLen));
    p += 46 + nameLen + extraLen + commentLen;
    if (name.endsWith("/")) continue;
    if (u32(b, local) !== 0x04034b50) throw new Error("bad ZIP local header");
    const start = local + 30 + u16(b, local + 26) + u16(b, local + 28);
    const raw = b.subarray(start, start + compressed);
    let data;
    if (method === 0) data = raw.slice();
    else if (method === 8) data = await inflateRaw(raw);
    else throw new Error(`unsupported ZIP compression method ${method} for ${name}`);
    entries.push([name, data]);
  }
  const roots = new Set(entries.map(([n]) => n.split("/", 1)[0]));
  const strip = roots.size === 1 && entries.every(([n]) => n.includes("/"));
  const files = {};
  for (const [name, data] of entries) {
    const rel = strip ? name.slice(name.indexOf("/") + 1) : name;
    if (!safePath(rel)) throw new Error(`unsafe path in bundle: ${name}`);
    files[rel] = data;
  }
  return files;
}
