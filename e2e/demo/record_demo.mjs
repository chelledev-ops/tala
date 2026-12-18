// Record the 3–5 minute demo video of the project-to-proof workflow.
//
//   PLAYWRIGHT=<path to playwright's index.mjs> node e2e/demo/record_demo.mjs [out-dir]
//
// Scenes use real artifacts only: the Testnet account and transactions as Horizon
// serves them, the browser verifier checking real bundles from e2e/bundles and
// e2e/tamper, and command-line output captured while recording. The browser
// maps talaapp.ph to 0.0.0.0, so the verifier runs with TALA blocked; every
// request the page makes is logged and shown at the end.
// SPDX-License-Identifier: MIT

import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, readFileSync, readdirSync, renameSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const ROOT = resolve(fileURLToPath(new URL("../..", import.meta.url)));
const OUT = resolve(process.argv[2] || join(ROOT, "e2e/demo/out"));
const { chromium } = await import(process.env.PLAYWRIGHT ? pathToFileURL(process.env.PLAYWRIGHT).href : "playwright");
const cfg = JSON.parse(readFileSync(join(ROOT, "e2e/testnet.json"), "utf8"));
const run1 = JSON.parse(readFileSync(join(ROOT, "e2e/runs/RUN-01.json"), "utf8"));
const tamper = JSON.parse(readFileSync(join(ROOT, "e2e/tamper/results.json"), "utf8"));
const log = readFileSync(join(ROOT, "e2e/TEST_LOG.md"), "utf8");
const bundle = (prefix, dir = "e2e/bundles") => join(ROOT, dir, readdirSync(join(ROOT, dir)).find((f) => f.startsWith(prefix)));
const W = 1280, H = 720;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// The verifier page, served locally as anyone could host it.
const PORT = 8766;
const server = spawn(process.platform === "win32" ? "python" : "python3", ["-m", "http.server", String(PORT), "--bind", "127.0.0.1"],
  { cwd: join(ROOT, "verifier"), stdio: "ignore" });
await sleep(1500);

const cli = (file) => {
  try {
    return execFileSync("node", [join(ROOT, "verifier/cli.mjs"), file], { encoding: "utf8" });
  } catch (e) {
    return e.stdout;
  }
};

const browser = await chromium.launch({ args: ["--host-resolver-rules=MAP talaapp.ph 0.0.0.0, MAP *.talaapp.ph 0.0.0.0"] });
mkdirSync(OUT, { recursive: true });
const context = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: OUT, size: { width: W, height: H } } });
const page = await context.newPage();
const requests = [];
page.on("request", (r) => requests.push(r.url()));

const CARD_CSS = `body{margin:0;height:100vh;display:flex;flex-direction:column;justify-content:center;padding:0 90px;
  background:#0b192c;color:#fff;font:28px/1.45 system-ui,Segoe UI,sans-serif}h1{font-size:54px;margin:0 0 18px}
  h2{font-size:40px;margin:0 0 18px}p{margin:8px 0;color:#c9d4e2}.k{color:#6ee7b7}.b{color:#fca5a5}
  pre{font:17px/1.4 ui-monospace,Consolas,monospace;background:#020617;color:#e2e8f0;padding:20px;border-radius:10px;white-space:pre-wrap;max-height:560px;overflow:hidden}`;

async function card(html, ms) {
  await page.setContent(`<!doctype html><meta charset=utf-8><style>${CARD_CSS}</style><body>${html}</body>`);
  await sleep(ms);
}

async function caption(text) {
  await page.evaluate((t) => {
    let el = document.getElementById("__cap");
    if (!el) {
      el = document.createElement("div");
      el.id = "__cap";
      el.style.cssText = "position:fixed;left:0;right:0;bottom:0;z-index:99999;padding:14px 28px;background:rgba(11,25,44,.92);color:#fff;font:22px/1.4 system-ui,sans-serif";
      document.body.append(el);
    }
    el.textContent = t;
  }, text);
}

async function scroll(px, steps = 10, ms = 400) {
  for (let k = 0; k < steps; k++) {
    await page.mouse.wheel(0, px / steps);
    await sleep(ms);
  }
}

// 1. Title
await card(`<h1>TALA: checking a public-project record without TALA</h1>
  <p>Two-party attestation on Stellar Testnet, a portable evidence bundle, and an open-source verifier.</p>
  <p>All documents in this demo are synthetic. Recorded ${new Date().toISOString().slice(0, 10)}.</p>`, 9000);

// 2. The workflow
await card(`<h2>Project → evidence → proof</h2>
  <p>1. LGU staff upload milestone evidence; a reviewer approves each document.</p>
  <p>2. TALA computes the package's SHA-256 commitment from the published specification.</p>
  <p>3. TALA signs the Stellar transaction. <span class=k>The reviewer co-signs in their own wallet.</span></p>
  <p>4. The account needs both signatures, so TALA cannot record or replace a commitment alone.</p>
  <p>5. Anyone with the bundle checks it against Stellar, with TALA's servers out of the picture.</p>`, 16000);

// 3. The two-party account, read from Horizon (the public Stellar API)
async function horizonPage(url) {
  await page.goto(url, { waitUntil: "domcontentloaded" });
  await page.addStyleTag({ content: "pre{font:19px/1.45 ui-monospace,Consolas,monospace !important;white-space:pre-wrap !important;padding:16px 24px 90px}" });
  await sleep(1500);
}
await horizonPage(`${cfg.horizon}/accounts/${cfg.account}`);
await caption("The attestation account on Stellar Testnet, straight from Horizon.");
await sleep(5000);
await page.evaluate(() => {
  const pre = document.querySelector("pre");
  const at = pre ? pre.textContent.indexOf('"thresholds"') : -1;
  if (at > 0) window.scrollTo(0, (at / pre.textContent.length) * document.body.scrollHeight - 120);
});
await caption("Thresholds 2/2/2. Signers: TALA weight 1, reviewer weight 1, the account's own master key weight 0.");
await sleep(9000);
await scroll(400, 6, 600);
await caption("So every attestation, and every change of signers, needs both keys.");
await sleep(7000);

// 4. One end-to-end run's transaction
await horizonPage(`${cfg.horizon}/transactions/${run1.stellar.tx_hash}`);
await caption(`End-to-end run RUN-01: package ${run1.package.code}, ledger ${run1.stellar.ledger}. The hash memo is the package's commitment.`);
await sleep(7000);
await page.evaluate(() => {
  const pre = document.querySelector("pre");
  const at = pre ? pre.textContent.indexOf('"memo_type"') : -1;
  if (at > 0) window.scrollTo(0, (at / pre.textContent.length) * document.body.scrollHeight - 200);
});
await caption("Two signatures, TALA's and the reviewer's. Only a 32-byte hash is on-chain: no documents, no personal data.");
await sleep(10000);

// 5. The browser verifier with TALA blocked
await page.goto(`http://127.0.0.1:${PORT}/index.html`);
await sleep(1500);
await caption("The standalone verifier (MIT). This browser resolves talaapp.ph to 0.0.0.0: TALA is unreachable.");
await sleep(7000);
await page.setInputFiles("#file", bundle("RUN-01-"));
await page.waitForSelector("#verdict[data-result]", { timeout: 60000 });
await caption("RUN-01's bundle: commitment recomputed in the browser, transaction and signer history read from Horizon.");
await sleep(7000);
await scroll(500, 6, 600);
await caption("Every document verified. Both signers valid, checked against the account's signers at that ledger.");
await sleep(8000);
await scroll(1600, 10, 500);
await caption("Requests this page made: Horizon only. None to TALA.");
await sleep(8000);

// 6. Tampered bundles
await page.goto(`http://127.0.0.1:${PORT}/index.html`);
await page.setInputFiles("#file", bundle("T01-", "e2e/tamper"));
await page.waitForSelector("#verdict[data-result]", { timeout: 60000 });
await caption("Tamper test: one document's contents edited after attestation, checksums rewritten to hide it → MISMATCH.");
await sleep(7000);
await scroll(500, 5, 600);
await sleep(5000);

await page.goto(`http://127.0.0.1:${PORT}/index.html`);
await page.setInputFiles("#file", bundle("T07-", "e2e/tamper"));
await page.waitForSelector("#verdict[data-result]", { timeout: 60000 });
await caption("Tamper test: the milestone amount edited in the manifest → the commitment no longer matches Stellar → MISMATCH.");
await sleep(10000);

await page.goto(`http://127.0.0.1:${PORT}/index.html`);
await page.setInputFiles("#file", bundle("T10-", "e2e/tamper"));
await page.waitForSelector("#verdict[data-result]", { timeout: 60000 });
await caption("A manifest-only bundle (holder not authorized for the files) → MANIFEST MATCH: co-signed, but files not checked.");
await sleep(7000);
await scroll(400, 5, 600);
await sleep(5000);

// 7. Single-party attempts on Testnet
const auth = tamper.rows.filter((r) => r.category === "single-party authorization");
await card(`<h2>One signature is not enough</h2>
  ${auth.map((r) => `<p>${r.title}: <span class=${r.observed.startsWith("rejected") ? "b" : "k"}>${r.observed}</span></p>`).join("")}
  <p>Real submissions to Stellar Testnet from the two-party account (e2e/TAMPER_MATRIX.md).</p>`, 18000);

// 8. The command line, captured now
const out = cli(bundle("RUN-05-")).split("\n");
const keep = out.filter((l) => /^(Commitment|Stellar|Documents|  |Signers|Requests|Result|\[FAIL\])/.test(l) || l.includes("hash memo")).slice(0, 26);
await card(`<h2>Same check on the command line</h2><pre>$ node verifier/cli.mjs RUN-05-….zip\n${keep.join("\n").replace(/</g, "&lt;")}</pre>`, 16000);

// 9. Results and limits
const pick = (re) => (log.match(re) || [, "?"])[1];
await card(`<h2>Results</h2>
  <p>End-to-end Testnet runs: <span class=k>${pick(/two-party attestation \| \*\*(.+?)\*\*/)}</span></p>
  <p>Verifications with TALA's website and API blocked: <span class=k>${pick(/API blocked \| \*\*(.+?)\*\*/)}</span> · requests to TALA: <span class=k>${pick(/requests from the standalone verifier to TALA \| \*\*(.+?)\*\*/)}</span></p>
  <p>Tamper matrix: <span class=k>${pick(/Tamper matrix, every result recorded \| \*\*(.+?)\*\*/)}</span></p>
  <p>Python backend vs JavaScript verifier, every test vector: <span class=k>${pick(/every test vector \| \*\*(.+?)\*\*/)}</span></p>`, 15000);
await card(`<h2>What a match proves, and what it does not</h2>
  <p class=k>It proves the bundle is the one TALA and the reviewer recorded on Stellar, unchanged since.</p>
  <p>It does not prove the information is true or complete, that the work was done, or that an LGU approved it.</p>
  <p>Testnet only; history is lost at a Testnet reset. Guide: verification/VERIFIER_GUIDE.md</p>`, 14000);

const video = page.video();
await context.close();
await browser.close();
server.kill();
const path = await video.path();
const final = join(OUT, "tala-demo.webm");
renameSync(path, final);
const offending = requests.filter((u) => u.includes("talaapp"));
console.log(`video: ${final}`);
console.log(`requests to talaapp.ph during the recording: ${offending.length}`);
