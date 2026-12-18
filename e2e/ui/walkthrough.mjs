// Browser walkthrough of the project and milestone editor and the two-party Review and Sign flow,
// against the local pilot-mode backend (e2e/stack.py) and Stellar Testnet.
//
//   (cd frontend && REACT_APP_BACKEND_URL=http://127.0.0.1:8011 REACT_APP_PILOT_MODE=1 yarn build)
//   PLAYWRIGHT=<path to playwright index.mjs> node e2e/ui/walkthrough.mjs
//
// Every screen is the real app. One step is not driven in the browser: approving the transaction inside a
// wallet extension. There the reviewer key in e2e/.secrets/reviewer.env signs the same XDR the page shows
// (e2e/ui/reviewer_sign.py), and the signed XDR goes to the same co-sign route the page calls.
// Writes e2e/ui/walkthrough.json and screenshots in e2e/ui/screens/.
// SPDX-License-Identifier: MIT

import { execFileSync } from "node:child_process";
import { createReadStream, existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const ROOT = resolve(fileURLToPath(new URL("../..", import.meta.url)));
const BUILD = join(ROOT, "frontend/build");
const SHOTS = join(ROOT, "e2e/ui/screens");
const API = "http://127.0.0.1:8011/api";
const APP = "http://localhost:3000";
const { chromium } = await import(process.env.PLAYWRIGHT ? pathToFileURL(process.env.PLAYWRIGHT).href : "playwright");
const env = Object.fromEntries(readFileSync(join(ROOT, "e2e/.secrets/backend.env"), "utf8").split("\n").filter((l) => l.includes("=")).map((l) => [l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1).trim()]));
const log = { started_at: new Date().toISOString(), steps: [] };
const step = (name, info = {}) => { log.steps.push({ step: name, at: new Date().toISOString(), ...info }); console.log(`- ${name}`); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
mkdirSync(SHOTS, { recursive: true });

// The built frontend, served with a single-page-app fallback.
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".svg": "image/svg+xml", ".json": "application/json", ".ico": "image/x-icon" };
const server = createServer((req, res) => {
  const path = join(BUILD, decodeURIComponent(new URL(req.url, APP).pathname));
  const file = existsSync(path) && statSync(path).isFile() ? path : join(BUILD, "index.html");
  res.writeHead(200, { "Content-Type": TYPES[extname(file)] || "application/octet-stream" });
  createReadStream(file).pipe(res);
}).listen(3000, "127.0.0.1");

async function apiCall(method, path, token, body) {
  const res = await fetch(API + path, { method, headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) }, body: body ? JSON.stringify(body) : undefined });
  const text = await res.text();
  return { status: res.status, body: text ? JSON.parse(text) : null };
}
const token = async (role) => (await apiCall("POST", "/auth/login", null, { email: env[`${role}_EMAIL`], password: env[`${role}_PASSWORD`] })).body.token;

const browser = await chromium.launch();
async function signedIn(role) {
  const ctx = await browser.newContext({ viewport: { width: 1360, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(`${APP}/login`);
  await page.fill('[data-testid="login-email"]', env[`${role}_EMAIL`]);
  await page.fill('[data-testid="login-password"]', env[`${role}_PASSWORD`]);
  await page.click('[data-testid="login-submit"]');
  await page.waitForURL(/dashboard/, { timeout: 20000 });
  return { ctx, page };
}
const shot = async (page, name) => { await sleep(600); await page.screenshot({ path: join(SHOTS, `${name}.png`), fullPage: false }); return `e2e/ui/screens/${name}.png`; };

const stamp = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, "");
const code = `PRJ-UI-${stamp}`;

// 1. The administrator creates a project and a milestone in the editor.
const admin = await signedIn("ADMIN");
let p = admin.page;
await p.goto(`${APP}/records`);
await p.click('[data-testid="new-project"]');
await p.fill('[data-testid="field-project_code"]', code);
await p.selectOption('[data-testid="field-lgu_id"]', { index: 1 });
await p.fill('[data-testid="field-name"]', "Barangay Drainage Improvement (UI walkthrough, synthetic)");
await p.fill('[data-testid="field-value"]', "3400000");
await p.fill('[data-testid="field-start_date"]', "2027-01-11");
await p.fill('[data-testid="field-target_completion"]', "2027-05-29");
await p.fill('[data-testid="field-progress"]', "0");
await shot(p, "01-new-project-form");
await p.click('[data-testid="save-project"]');
await p.waitForSelector('[data-testid="add-milestone"]', { timeout: 20000 });
step("project created in the editor", { project_code: code, screenshot: await shot(p, "02-project-created") });
await p.click('[data-testid="add-milestone"]');
const m = p.locator('[data-testid="milestone-new"]');
await m.locator('[data-testid="field-event"]').fill("Budget Approved");
await m.locator('[data-testid="field-date"]').fill("2027-01-11");
await m.locator('[data-testid="field-responsible_office"]').fill("Sangguniang Bayan");
await m.locator('[data-testid="field-amount"]').fill("3400000");
await m.locator('[data-testid="field-status"]').selectOption("Completed");
await m.locator('[data-testid="field-verification_status"]').selectOption("Approved");
await m.locator('[data-testid="save-milestone"]').click();
await p.waitForSelector('[data-testid="edit-milestone-1"]', { timeout: 20000 });
step("milestone added in the editor", { screenshot: await shot(p, "03-milestone-added") });

// 2. Evidence goes in and is approved through the API (the same routes the project page uses).
const adminTok = await token("ADMIN"), reviewerTok = await token("REVIEWER"), auditorTok = await token("AUDITOR");
const project = (await apiCall("GET", "/projects")).body.find((x) => x.project_code === code);
const detail = (await apiCall("GET", `/projects/${project.id}`)).body;
const milestone = detail.milestones[0];
const docIds = [];
for (const [name, type, body] of [["Appropriation ordinance (UI walkthrough)", "Appropriation Ordinance", "SYNTHETIC ordinance for the UI walkthrough"],
  ["Notice of award (UI walkthrough)", "Notice of Award", "SYNTHETIC notice of award for the UI walkthrough"]]) {
  const fd = new FormData();
  fd.append("name", name);
  fd.append("document_type", type);
  fd.append("file", new Blob([`${body}\n${new Date().toISOString()}\n`], { type: "text/plain" }), `${type.toLowerCase().replace(/ /g, "-")}.txt`);
  const res = await fetch(`${API}/milestones/${milestone.id}/evidence`, { method: "POST", headers: { Authorization: `Bearer ${adminTok}` }, body: fd });
  const doc = await res.json();
  docIds.push(doc.id);
  await apiCall("POST", `/evidence/${doc.id}/review`, reviewerTok, { decision: "Approved" });
}
const pkg = (await apiCall("POST", "/packages", adminTok, { project_id: project.id, milestone_id: milestone.id, document_ids: docIds })).body;
step("evidence uploaded, approved and packaged", { package_code: pkg.package_code, commitment: pkg.sha256 });

// 3. The administrator signs as TALA from the Packages page.
await p.goto(`${APP}/manage`);
await p.waitForSelector(`[data-testid="manage-prepare-${pkg.package_code}"]`);
await shot(p, "04-packages-sign-as-tala");
await p.click(`[data-testid="manage-prepare-${pkg.package_code}"]`);
await p.waitForSelector(`[data-testid="manage-waiting-${pkg.package_code}"]`, { timeout: 30000 });
step("TALA signed from the Packages page", { screenshot: await shot(p, "05-waiting-for-reviewer") });

// 4. The reviewer opens Review and Sign.
const reviewer = await signedIn("REVIEWER");
const r = reviewer.page;
await r.goto(`${APP}/review-sign`);
await r.waitForSelector(`[data-testid="pending-${pkg.package_code}"]`, { timeout: 20000 });
await r.locator(`[data-testid="pending-${pkg.package_code}"]`).scrollIntoViewIfNeeded();
step("the package waits on Review and Sign with matching commitments", { screenshot: await shot(r, "06-review-and-sign") });
await r.click('[data-testid="connect-wallet"]');
// Wait for the kit to finish detecting wallets (it shows "Loading wallets..." first).
for (let k = 0; k < 20 && (await r.getByText("Loading wallets").count()) > 0; k++) await sleep(500);
await sleep(800);
step("Connect wallet opens the Stellar Wallets Kit picker", { screenshot: await shot(r, "07-wallet-picker") });
await r.keyboard.press("Escape");

// 5. The reviewer's wallet signs (stand-in: the reviewer key file), and the signed XDR goes to the co-sign route.
const pending = (await apiCall("GET", "/two-party/pending", reviewerTok)).body.find((x) => x.package_code === pkg.package_code);
const signed = execFileSync(process.platform === "win32" ? "python" : "python3", [join(ROOT, "e2e/ui/reviewer_sign.py")], { input: pending.xdr, encoding: "utf8" }).trim();
const cosigned = await apiCall("POST", `/packages/${pkg.id}/two-party/cosign`, reviewerTok, { signed_xdr: signed });
step("reviewer co-signed; Testnet accepted", { status: cosigned.status, tx_hash: cosigned.body.stellar_tx, ledger: cosigned.body.stellar_ledger, explorer_url: cosigned.body.explorer_url });
await r.goto(`${APP}/review-sign`);
await sleep(1500);
step("the queue is empty again", { screenshot: await shot(r, "08-queue-empty") });

// 6. Attested fields are now locked in the editor, and the API refuses to change them.
await p.goto(`${APP}/records`);
await p.click(`[data-testid="pick-${code}"]`);
await p.waitForSelector('[data-testid="locks-note"]', { timeout: 20000 });
step("the editor locks the committed project fields", { screenshot: await shot(p, "09-project-fields-locked") });
await p.click('[data-testid="edit-milestone-1"]');
await sleep(800);
await p.locator(`[data-testid="milestone-form-${milestone.id}"]`).scrollIntoViewIfNeeded();
step("and the committed milestone fields", { screenshot: await shot(p, "10-milestone-fields-locked") });
const refused = await apiCall("PATCH", `/projects/${project.id}`, adminTok, { name: "Renamed after attestation" });
const allowed = await apiCall("PATCH", `/projects/${project.id}`, adminTok, { progress: 15 });
step("the API refuses a locked change and accepts a free one", { locked_status: refused.status, locked_message: refused.body.detail.message, free_status: allowed.status });

// 7. The bundle verifies, with the ledger and after a simulated reset.
const zip = await fetch(`${API}/packages/${pkg.id}/bundle`, { headers: { Authorization: `Bearer ${auditorTok}` } });
const bundlePath = join(ROOT, `e2e/bundles/UI-01-${pkg.package_code}.zip`);
writeFileSync(bundlePath, Buffer.from(await zip.arrayBuffer()));
const cli = (...flags) => { try { return JSON.parse(execFileSync("node", [join(ROOT, "verifier/cli.mjs"), bundlePath, "--json", ...flags], { encoding: "utf8" })); } catch (e) { return JSON.parse(e.stdout); } };
const live = cli(), offline = cli("--offline");
step("bundle verified", { bundle: `e2e/bundles/UI-01-${pkg.package_code}.zip`, ledger_result: live.result, signers: live.signers, offline_proof_result: offline.result, requests: live.requests });
const verify = (await apiCall("GET", `/verify/${project.id}/${pkg.id}`)).body;
await p.goto(`${APP}/verify/${project.id}/${pkg.id}`);
await sleep(2500);
step("TALA's verify page agrees", { result: verify.result, screenshot: await shot(p, "11-verify-page") });

log.finished_at = new Date().toISOString();
log.passed = cosigned.status === 200 && refused.status === 409 && allowed.status === 200 && live.result === "FULL MATCH" && offline.result === "SIGNED MATCH" && verify.result === "VERIFIED";
writeFileSync(join(ROOT, "e2e/ui/walkthrough.json"), JSON.stringify(log, null, 2) + "\n");
console.log(`passed: ${log.passed}`);
await browser.close();
server.close();
