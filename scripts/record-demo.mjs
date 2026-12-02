// Records a ~1-minute narrated demo video of the running app (one browser tab, calm pace,
// on-screen captions, highlighted clicks). Run it against the dev stack started by dev-up.ps1.
//
//   node scripts/record-demo.mjs [baseUrl] [outDir]
//   defaults: http://127.0.0.1:5000  docs/evidence/demo-1min
//
// Uses the installed Google Chrome via playwright-core. Reads the two API tokens from
// backend/.env inside this process only (needed in local mode); nothing secret is printed.
import { chromium } from "playwright-core";
import { existsSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync } from "node:fs";
import path from "node:path";

const BASE = (process.argv[2] ?? "http://127.0.0.1:5000").replace(/\/$/, "");
const OUT = process.argv[3] ?? path.join("docs", "evidence", "demo-1min");

function envValue(name) {
  const file = path.join("backend", ".env");
  if (!existsSync(file)) return "";
  const line = readFileSync(file, "utf8").split(/\r?\n/).find((l) => l.startsWith(name + "="));
  return line ? line.slice(name.length + 1).trim() : "";
}

const health = await (await fetch(BASE + "/api/health")).json();
if (!health.ok) throw new Error("The app is not healthy at " + BASE);
const isPublic = !!health.public_demo;
const adminToken = isPublic ? "" : envValue("ADMIN_API_TOKEN");
const issuerToken = isPublic ? "" : envValue("ISSUER_API_TOKEN");

if (existsSync(OUT)) rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({ channel: "chrome" });
const context = await browser.newContext({
  viewport: { width: 1280, height: 720 },
  recordVideo: { dir: OUT, size: { width: 1280, height: 720 } },
});
const page = await context.newPage();
const started = Date.now();
const T = 20_000;

const wait = (ms) => page.waitForTimeout(ms);

// Caption bar drawn with CSSOM (allowed by the page's Content-Security-Policy).
async function caption(text) {
  await page.evaluate((t) => {
    let el = document.getElementById("__demo_caption");
    if (!el) {
      el = document.createElement("div");
      el.id = "__demo_caption";
      Object.assign(el.style, {
        position: "fixed", left: "50%", bottom: "22px", transform: "translateX(-50%)", maxWidth: "86%",
        background: "rgba(23, 32, 51, 0.94)", color: "#ffffff", font: "600 21px/1.4 'Segoe UI', system-ui, sans-serif",
        padding: "12px 22px", borderRadius: "12px", zIndex: "99999", textAlign: "center",
        boxShadow: "0 8px 24px rgba(0,0,0,0.28)",
      });
      document.body.appendChild(el);
    }
    el.textContent = t;
  }, text);
}

async function go(url, text) {
  await page.goto(BASE + url);
  await page.waitForLoadState("networkidle");
  await caption(text);
}

async function show(selector) {
  const loc = page.locator(selector).first();
  await loc.waitFor({ state: "visible", timeout: T });
  await loc.evaluate((el) => el.scrollIntoView({ behavior: "smooth", block: "center" }));
  await wait(350);
  return loc;
}

async function press(selector) {
  const loc = await show(selector);
  await loc.evaluate((el) => {
    el.style.outline = "4px solid #f5a524";
    el.style.outlineOffset = "3px";
  });
  await wait(450);
  await loc.click();
}

async function type(selector, text, delay) {
  const loc = await show(selector);
  await loc.fill("");
  await loc.pressSequentially(text, { delay });
}

async function untilText(selector, text) {
  await page.locator(selector, { hasText: text }).first().waitFor({ state: "visible", timeout: T });
}

// ---- the demo -------------------------------------------------------------------------
await go("/", "A student ID the student controls: the university signs, the student holds, the library verifies");
await wait(2600);

await go("/admin", "1. Admin: Demo University is on the blockchain's trusted-issuer list");
if (!isPublic) await page.fill("#token", adminToken);
await page.click("#refresh");
await untilText("#issuer-rows", "trusted");
await show("#issuer-rows");
await wait(2000);

await go("/wallet", "2. The student's wallet creates its own key and DID, kept only in this browser");
await page.waitForFunction(() => document.querySelector("#my-did").textContent.startsWith("did:"));
await show("#my-did");
const did = (await page.textContent("#my-did")).trim();
await wait(2200);

await go("/issuer", "3. The university signs the credential and records only its hash on-chain");
if (!isPublic) await page.fill("#token", issuerToken);
await type("#holder-did", did, 10);
await press("#issue-btn");
await untilText("#issue-result", "Credential signed and anchored");
await show("#issue-result");
const code = (await page.textContent("#claim-code-out")).trim();
await wait(2500);

await go("/wallet", "4. The student claims it with the one-time code; the server deletes its copy");
await type("#claim-code", code, 50);
await press("#claim-btn");
await untilText("#cred-list", "DEMO-0001");
await show("#cred-list .card");
const credential = JSON.parse(await page.evaluate(() => localStorage.getItem("didwallet.credentials")))[0];
await wait(2200);

await go("/verifier", "5. Demo Library asks only for enrolment status and institution, with a one-time nonce");
await press("#create-request-btn");
await page.waitForFunction(() => document.querySelector("#request-id").textContent.startsWith("req_"));
await show("#request-out");
const req1 = (await page.textContent("#request-id")).trim();
await wait(1800);

await go("/wallet", "6. The wallet shows exactly what will be shared and waits for the student's consent");
await type("#request-id", req1, 25);
await press("#load-request-btn");
await show("#consent");
await wait(2600);
await press("#share-btn");
await untilText("#present-result", "granted");
await wait(700);

await go("/verifier#" + req1, "7. All seven checks pass: ACCESS GRANTED, showing only the requested claims");
await untilText("#decision-text", "ACCESS GRANTED");
await show("#decision");
await wait(3200);

await go("/issuer", "8. The university revokes the credential on-chain");
await press(`button[data-hash='${credential.proof.credentialHash}']`);
await untilText("#issue-result", "revoked on-chain");
await show("#issue-result");
await wait(2000);

await go("/verifier", "9. The student presents the same credential again…");
await press("#create-request-btn");
await page.waitForFunction((old) => {
  const t = document.querySelector("#request-id").textContent;
  return t.startsWith("req_") && t !== old;
}, "");
const req2 = (await page.textContent("#request-id")).trim();
await page.goto(BASE + "/wallet");
await caption("9. The student presents the same credential again…");
await type("#request-id", req2, 15);
await press("#load-request-btn");
await show("#consent");
await press("#share-btn");
await untilText("#present-result", "denied");

await go("/verifier#" + req2, "…and now ACCESS DENIED: the issuer has revoked it");
await untilText("#decision-text", "ACCESS DENIED");
await show("#decision");
await wait(3000);

await caption("10. Change one word in the credential and the university's signature no longer matches");
const tampered = structuredClone(credential);
tampered.credentialSubject.enrollmentStatus = "graduated";
await show("#paste");
await page.fill("#paste", JSON.stringify(tampered, null, 2));
await press("#check-btn");
await untilText("#check-code", "BAD_SIGNATURE");
await show("#check-out");
await wait(2800);

await go("/activity", "On-chain there are only addresses and hashes. No names, no student IDs");
await show("#event-rows");
await wait(3200);

const seconds = Math.round((Date.now() - started) / 1000);
await context.close();
await browser.close();

const video = readdirSync(OUT).find((f) => f.endsWith(".webm"));
if (video) renameSync(path.join(OUT, video), path.join(OUT, "demo-1-minute.webm"));
console.log(JSON.stringify({ ok: true, seconds, video: path.join(OUT, "demo-1-minute.webm") }));
