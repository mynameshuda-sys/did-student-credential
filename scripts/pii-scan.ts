// PII scan (Phase 7, NFR-1/NFR-2).
// 1. Seeds a credential with unmistakable synthetic values through the running backend
//    (issue -> claim -> present -> revoke), so every code path that might log or publish
//    data is exercised.
// 2. Scans EVERY block, transaction input and event log on the local chain, the backend
//    log file and the audit_log table for those values (as text and as UTF-8 hex).
// 3. Positive control: "Demo University" IS meant to be on-chain, so the chain scan must find it.
// Exit code 1 if a marker is found anywhere, or if the control fails.
//
// Needs: the local chain (npx hardhat node), the contract deployed + seeded, and Flask running.
// Run:   npx hardhat run scripts/pii-scan.ts --network localhost
// The issuer token is read from the ISSUER_API_TOKEN env var or backend/.env (never printed).
import { network } from "hardhat";
import { Wallet, getBytes, keccak256, toUtf8Bytes } from "ethers";
import { existsSync, readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import path from "node:path";

const BACKEND = process.env.BACKEND_URL ?? "http://127.0.0.1:5000";
const MARKERS = ["PIISCAN-12345", "PIISCAN Programme Zeta"];
const CONTROL = "Demo University";

function envValue(name: string, fallback = ""): string {
  if (process.env[name]) return process.env[name] as string;
  const file = path.join("backend", ".env");
  if (!existsSync(file)) return fallback;
  for (const line of readFileSync(file, "utf8").split(/\r?\n/)) {
    const m = line.match(new RegExp(`^\\s*${name}\\s*=\\s*(.*)\\s*$`));
    if (m) return m[1].trim();
  }
  return fallback;
}

function needlesFor(values: string[]): string[] {
  const out: string[] = [];
  for (const v of values) out.push(v.toLowerCase(), Buffer.from(v, "utf8").toString("hex"));
  return out;
}

async function api(p: string, body?: unknown, headers: Record<string, string> = {}) {
  const resp = await fetch(BACKEND + p, {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json", ...headers },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data: any = await resp.json();
  if (!resp.ok) throw new Error(`${p} -> HTTP ${resp.status} ${data.error ?? ""}`);
  return data;
}

// ----- 1. seed -------------------------------------------------------------------
const issuerToken = envValue("ISSUER_API_TOKEN");
if (!issuerToken) throw new Error("ISSUER_API_TOKEN not set (env or backend/.env)");
const holder = Wallet.createRandom();
const holderDid = "did:ethr:0x7a69:" + holder.address;

const issued = await api(
  "/api/issuer/credentials",
  { holder_did: holderDid, label: "pii-scan run", student_id: MARKERS[0], programme: MARKERS[1], enrollment_status: "enrolled" },
  { "X-Issuer-Token": issuerToken },
);
const { credential } = await api("/api/wallet/claim", { claim_code: issued.claim_code });
const req = await api("/api/verifier/requests", { verifier_name: "PII Scan", requested_claims: ["studentId", "programme"] });
const payload: Record<string, string> = {
  credentialHash: credential.proof.credentialHash, holder: holderDid, nonce: req.nonce, requestId: req.request_id, type: "HolderProof",
};
const canonical = "{" + Object.keys(payload).sort().map((k) => JSON.stringify(k) + ":" + JSON.stringify(payload[k])).join(",") + "}";
const payloadHash = keccak256(toUtf8Bytes(canonical));
const verdict = await api("/api/verifier/presentations", {
  type: "StudentPresentation", holder: holderDid, requestId: req.request_id, nonce: req.nonce, verifiableCredential: credential,
  holderProof: { type: "EthereumEip191Signature", payloadHash, signature: await holder.signMessage(getBytes(payloadHash)) },
});
const revoked = await api(`/api/issuer/credentials/${issued.credential_hash}/revoke`, {}, { "X-Issuer-Token": issuerToken });
console.log(`Seeded credential ${issued.credential_hash.slice(0, 10)}… (verification: ${verdict.access}, revoked in ${revoked.tx_hash.slice(0, 10)}…)`);
console.log(`Markers: ${MARKERS.map((m) => JSON.stringify(m)).join(", ")}`);

// ----- 2. scan ---------------------------------------------------------------------
const { ethers } = await network.create({ network: "localhost" });
const provider = ethers.provider;
const markerNeedles = needlesFor(MARKERS);
const controlNeedles = needlesFor([CONTROL]);
const results: { place: string; scanned: string; hits: string[] }[] = [];
let controlHits = 0;

const latest = await provider.getBlockNumber();
const txHits: string[] = [];
let txCount = 0;
for (let n = 0; n <= latest; n++) {
  const block = await provider.getBlock(n, true);
  for (const tx of block?.prefetchedTransactions ?? []) {
    txCount++;
    const text = tx.data.toLowerCase();
    if (markerNeedles.some((nd) => text.includes(nd))) txHits.push(`block ${n} tx ${tx.hash}`);
    if (controlNeedles.some((nd) => text.includes(nd))) controlHits++;
  }
}
results.push({ place: "Transaction inputs", scanned: `${latest + 1} blocks, ${txCount} transactions`, hits: txHits });

const logs = await provider.getLogs({ fromBlock: 0, toBlock: "latest" });
const logHits: string[] = [];
for (const log of logs) {
  const text = (log.data + log.topics.join("")).toLowerCase();
  if (markerNeedles.some((nd) => text.includes(nd))) logHits.push(`block ${log.blockNumber} log ${log.index}`);
  if (controlNeedles.some((nd) => text.includes(nd))) controlHits++;
}
results.push({ place: "Event logs", scanned: `${logs.length} logs`, hits: logHits });

const logFile = envValue("LOG_FILE", "backend/instance/app.log");
if (existsSync(logFile)) {
  const text = readFileSync(logFile, "utf8").toLowerCase();
  results.push({ place: `Backend log (${logFile})`, scanned: `${text.split("\n").length} lines`, hits: markerNeedles.filter((nd) => text.includes(nd)) });
} else {
  results.push({ place: `Backend log (${logFile})`, scanned: "FILE MISSING", hits: ["log file not found"] });
}

const dbFile = envValue("DATABASE_PATH", "backend/instance/app.db");
const db = new DatabaseSync(dbFile, { readOnly: true });
const auditRows = db.prepare("SELECT * FROM audit_log").all();
const auditText = JSON.stringify(auditRows).toLowerCase();
results.push({ place: "audit_log table", scanned: `${auditRows.length} rows`, hits: markerNeedles.filter((nd) => auditText.includes(nd)) });
const offerRows = db.prepare("SELECT COUNT(*) AS n FROM offers WHERE credential_hash = ?").get(issued.credential_hash) as any;
results.push({ place: "offers table (server copy deleted on claim)", scanned: "seeded credential", hits: offerRows.n ? ["offer still present"] : [] });
db.close();

// ----- 3. report ---------------------------------------------------------------------
let failed = false;
console.log("");
for (const r of results) {
  const ok = r.hits.length === 0;
  failed ||= !ok;
  console.log(`${ok ? "PASS" : "FAIL"}  ${r.place.padEnd(48)} ${r.scanned}${ok ? "" : "  hits: " + r.hits.join("; ")}`);
}
const controlOk = controlHits > 0;
failed ||= !controlOk;
console.log(`${controlOk ? "PASS" : "FAIL"}  ${"Positive control (issuer name is on-chain)".padEnd(48)} ${controlHits} hit(s) for "${CONTROL}"`);
console.log("");
console.log(failed ? "PII SCAN FAILED" : "PII SCAN PASSED: no marker value found on-chain, in event logs, in the backend log or in audit_log");
process.exitCode = failed ? 1 : 0;
