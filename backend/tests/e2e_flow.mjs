// Browser end-to-end flow (Playwright, driving the locally installed Google Chrome).
// Called by backend/tests/test_e2e_ui.py, which provides a fresh test chain + Flask server.
// Usage: node backend/tests/e2e_flow.mjs '<json config>'
//   config: { base, adminToken, issuerToken, issuerAddress, shotsDir, videoDir, slowMo }
// Prints one JSON line {ok, steps, consoleErrors, error?}; exit code 0 only if every step passed.
import { chromium } from "playwright-core";
import { mkdirSync, readdirSync, renameSync, rmSync, existsSync } from "node:fs";
import path from "node:path";

const cfg = JSON.parse(process.argv[2]);
const steps = [];
const consoleErrors = [];
const T = 15_000;

mkdirSync(cfg.shotsDir, { recursive: true });
try {
  if (existsSync(cfg.videoDir)) rmSync(cfg.videoDir, { recursive: true, force: true });
} catch (e) {
  // Windows locks videos that are open in a player or editor; record into a fresh folder instead.
  cfg.videoDir = cfg.videoDir + "-" + Date.now();
}
mkdirSync(cfg.videoDir, { recursive: true });

function check(cond, message) {
  if (!cond) throw new Error("Assertion failed: " + message);
}
async function seeText(page, selector, text) {
  await page.locator(selector, { hasText: text }).first().waitFor({ state: "visible", timeout: T });
}
async function exactText(page, selector, expected) {
  await page.waitForFunction(([s, e]) => document.querySelector(s)?.textContent?.trim() === e, [selector, expected], { timeout: T });
}
async function step(name, fn) {
  const started = Date.now();
  await fn();
  steps.push({ name, ms: Date.now() - started });
}

const browser = await chromium.launch({ channel: "chrome", slowMo: cfg.slowMo ?? 120 });
const context = await browser.newContext({
  viewport: { width: 1280, height: 860 },
  recordVideo: { dir: cfg.videoDir, size: { width: 1280, height: 860 } },
});
await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: cfg.base });
// Every HTTP error response is recorded with its URL. Only the deliberate second claim of a
// used code (POST /api/wallet/claim -> 404) is expected; anything else fails the test.
const failedResponses = [];
const EXPECTED_FAILURES = new Set(["POST /api/wallet/claim 404"]);
const watch = (p) => {
  p.on("console", (m) => {
    // "Failed to load resource" duplicates an HTTP error already tracked by URL below.
    if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) consoleErrors.push(m.text());
  });
  p.on("pageerror", (e) => consoleErrors.push(String(e)));
  p.on("response", (r) => {
    if (r.status() >= 400) failedResponses.push(`${r.request().method()} ${new URL(r.url()).pathname} ${r.status()}`);
  });
};
const page = await context.newPage();
watch(page);
const shot = (name, target = page) => target.screenshot({ path: path.join(cfg.shotsDir, name), fullPage: true });

let ok = false;
let error;
try {
  await step("home shows the chain is connected", async () => {
    await page.goto(cfg.base + "/");
    await seeText(page, "#health", "connected");
    if (cfg.publicDemo) await seeText(page, ".public-banner", "Public demo");
    await shot("00-home-status.png");
  });

  await step(cfg.seeded ? "admin sees Demo University already trusted (seeded by dev-up)" : "admin registers Demo University (owner-only)", async () => {
    await page.goto(cfg.base + "/admin");
    if (!cfg.publicDemo) await page.fill("#token", cfg.adminToken);
    if (!cfg.publicDemo) await page.waitForFunction((a) => document.querySelector("#issuer-address").value === a, cfg.issuerAddress, { timeout: T });
    if (cfg.publicDemo) {
      await seeText(page, "main", "registering and deactivating issuers is turned off");
    } else if (cfg.seeded) {
      await page.click("#refresh");
    } else {
      await page.click("#register-btn");
      await seeText(page, "#register-result", "Issuer registered on-chain");
    }
    await seeText(page, "#issuer-rows", "Demo University");
    await seeText(page, "#issuer-rows", "trusted");
    await shot("01-admin-issuer-registered.png");
  });

  let did;
  await step("wallet creates the student key and DID", async () => {
    await page.goto(cfg.base + "/wallet");
    await page.waitForFunction(() => document.querySelector("#my-did").textContent.startsWith("did:"), null, { timeout: T });
    did = (await page.textContent("#my-did")).trim();
    check(/^did:ethr:0x7a69:0x[0-9a-fA-F]{40}$/.test(did), "DID format " + did);
    await seeText(page, ".banner.warn", "unencrypted");
    await shot("02-wallet-identity.png");
  });

  let claimCode;
  await step("issuer signs + anchors a credential and shows a claim code", async () => {
    await page.goto(cfg.base + "/issuer");
    if (!cfg.publicDemo) await page.fill("#token", cfg.issuerToken);
    await page.fill("#holder-did", did);
    await page.click("#issue-btn");
    await seeText(page, "#issue-result", "Credential signed and anchored");
    claimCode = (await page.textContent("#claim-code-out")).trim();
    check(/^[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}$/.test(claimCode), "claim code format");
    await shot("03-issuer-claim-code.png");
  });

  let credential;
  await step("wallet claims the credential once", async () => {
    await page.goto(cfg.base + "/wallet");
    await page.fill("#claim-code", claimCode);
    await page.click("#claim-btn");
    await seeText(page, "#claim-result", "Credential claimed");
    check((await page.locator("#cred-list .card").count()) === 1, "one credential card");
    await seeText(page, "#cred-list", "DEMO-0001");
    await shot("04-wallet-credential-stored.png");
    credential = JSON.parse(await page.evaluate(() => localStorage.getItem("didwallet.credentials")))[0];
    // claiming the same code again must fail
    await page.fill("#claim-code", claimCode);
    await page.click("#claim-btn");
    await seeText(page, "#claim-result", "not valid or has already been used");
  });

  const verifier = await context.newPage();
  watch(verifier);
  let requestId;
  await step("verifier creates a request; wallet shows consent; Share -> ACCESS GRANTED", async () => {
    await verifier.goto(cfg.base + "/verifier");
    await verifier.click("#create-request-btn");
    await verifier.waitForFunction(() => document.querySelector("#request-id").textContent.startsWith("req_"), null, { timeout: T });
    requestId = (await verifier.textContent("#request-id")).trim();
    await shot("05-verifier-request.png", verifier);

    await page.bringToFront();
    await page.fill("#request-id", requestId);
    await page.click("#load-request-btn");
    await page.locator("#consent").waitFor({ state: "visible", timeout: T });
    await exactText(page, "#consent-verifier", "Demo Library");
    await seeText(page, "#consent-claims", "Enrolment status");
    check(!(await page.textContent("#consent-claims")).includes("Student ID"), "consent lists only requested claims");
    await shot("06-wallet-consent.png");
    await page.click("#share-btn");
    await seeText(page, "#present-result", "granted access");

    await verifier.bringToFront();
    await exactText(verifier, "#decision-text", "ACCESS GRANTED");
    await exactText(verifier, "#reason-code", "OK");
    await seeText(verifier, "#disclosed", "enrolled");
    check(!(await verifier.textContent("#decision")).includes("DEMO-0001"), "student ID not disclosed");
    await shot("T1-valid-granted.png", verifier);
  });

  await step("issuer revokes the credential on-chain", async () => {
    await page.bringToFront();
    await page.goto(cfg.base + "/issuer");
    await page.click(`button[data-hash='${credential.proof.credentialHash}']`);
    await seeText(page, "#issue-result", "Credential revoked on-chain");
    await seeText(page, "#cred-rows", "Revoked");
    await shot("T4-revoke-tx.png");
  });

  await step("presenting again -> ACCESS DENIED: REVOKED", async () => {
    await verifier.bringToFront();
    await verifier.click("#create-request-btn");
    await verifier.waitForFunction((old) => {
      const t = document.querySelector("#request-id").textContent;
      return t.startsWith("req_") && t !== old;
    }, requestId, { timeout: T });
    const requestId2 = (await verifier.textContent("#request-id")).trim();
    await page.bringToFront();
    await page.goto(cfg.base + "/wallet");
    await page.fill("#request-id", requestId2);
    await page.click("#load-request-btn");
    await page.locator("#consent").waitFor({ state: "visible", timeout: T });
    await page.click("#share-btn");
    await seeText(page, "#present-result", "denied access");
    await verifier.bringToFront();
    await exactText(verifier, "#decision-text", "ACCESS DENIED");
    await exactText(verifier, "#reason-code", "REVOKED");
    await seeText(verifier, "#decision", "The issuer has revoked this credential.");
    await shot("T4-revoked-denied.png", verifier);
  });

  await step("tampered credential in the paste-in box -> BAD_SIGNATURE (not an access decision)", async () => {
    const tampered = structuredClone(credential);
    tampered.credentialSubject.enrollmentStatus = "graduated";
    await verifier.fill("#paste", JSON.stringify(tampered, null, 2));
    await verifier.click("#check-btn");
    await exactText(verifier, "#check-code", "BAD_SIGNATURE");
    await seeText(verifier, "#check-out", "access needs a full presentation");
    await shot("T2-tampered-bad-signature.png", verifier);
  });

  await step("activity page shows hashes/addresses only", async () => {
    await page.bringToFront();
    await page.goto(cfg.base + "/activity");
    await page.locator("#event-rows tr[data-event='CredentialRevoked']").first().waitFor({ timeout: T });
    await seeText(page, "#event-rows", credential.proof.credentialHash);
    check(!(await page.textContent("#event-rows")).includes("DEMO-0001"), "no student ID on activity page");
    await shot("09-activity-onchain.png");
  });

  const unexpected = failedResponses.filter((f) => !EXPECTED_FAILURES.has(f));
  check(failedResponses.includes("POST /api/wallet/claim 404"), "re-using a claim code was rejected with 404");
  ok = consoleErrors.length === 0 && unexpected.length === 0;
  if (!ok) error = `console errors: ${JSON.stringify(consoleErrors)}; unexpected HTTP errors: ${JSON.stringify(unexpected)}`;
} catch (e) {
  error = String(e && e.message ? e.message.split("\n")[0] : e);
  await shot("FAILED-last-state.png").catch(() => {});
} finally {
  await context.close();
  await browser.close();
}

// Name the two recordings (main tab and verifier tab) by creation order.
const videos = readdirSync(cfg.videoDir).filter((f) => f.endsWith(".webm"))
  .map((f) => path.join(cfg.videoDir, f));
const names = ["demo-run-main-tab.webm", "demo-run-verifier-tab.webm"];
videos.slice(0, 2).forEach((v, i) => renameSync(v, path.join(cfg.videoDir, names[i])));

console.log(JSON.stringify({ ok, steps, consoleErrors, failedResponses, error, browser: "Google Chrome (installed)" }));
process.exitCode = ok ? 0 : 1;
