"use strict";
// One-page app with five views (#admin, #issuer, #wallet, #verifier, #activity).
// Every value is written with textContent (never innerHTML). The holder key and credentials
// live only in this browser's localStorage; the issuer/admin keys never reach the browser.
const $ = (id) => document.getElementById(id);
const LABELS = { studentId: "Student ID", institution: "Institution", programme: "Programme", enrollmentStatus: "Enrolment status" };
let health = {};

function el(tag, text, cls) {
  const n = document.createElement(tag);
  if (text !== undefined && text !== null) n.textContent = String(text);
  if (cls) n.className = cls;
  return n;
}
function row(...cells) {
  const tr = el("tr");
  cells.forEach((c) => tr.appendChild(c instanceof Node ? (() => { const td = el("td"); td.appendChild(c); return td; })() : el("td", c)));
  return tr;
}
async function api(path, { method = "GET", body, token } = {}) {
  const headers = { "Content-Type": "application/json", ...(token || {}) };
  try {
    const r = await fetch(path, { method, headers, body: body === undefined ? undefined : typeof body === "string" ? body : JSON.stringify(body) });
    return { ok: r.ok, data: await r.json() };
  } catch (e) {
    return { ok: false, data: { error: "NETWORK", message: "Could not reach the server." } };
  }
}
function show(box, kind, title, rows = []) {
  box.hidden = false;
  box.className = "result " + kind;
  box.replaceChildren(el("b", title));
  rows.forEach(([k, v]) => box.appendChild(el("div", k + ": " + v, "mono")));
}
const showError = (box, d) => show(box, "bad", d.message || "Request failed.", d.error ? [["Code", d.error]] : []);
function checksList(checks) {
  const ul = el("ul", null, "checks");
  (checks || []).forEach((c) => ul.appendChild(el("li", c.label, c.status)));
  return ul;
}
async function busy(btn, fn) { btn.disabled = true; try { await fn(); } finally { btn.disabled = false; } }
function tokenField(id, header) {
  const input = $(id);
  input.value = sessionStorage.getItem(id) || "";
  input.addEventListener("input", () => sessionStorage.setItem(id, input.value.trim()));
  return () => ({ [header]: input.value.trim() });
}
const adminToken = tokenField("admin-token", "X-Admin-Token");
const issuerToken = tokenField("issuer-token", "X-Issuer-Token");

// ---------------- routing
function route() {
  const view = location.hash.slice(1) || "home";
  document.querySelectorAll(".view").forEach((s) => { s.hidden = s.id !== "view-" + view; });
  ({ admin: loadIssuers, issuer: loadCredentials, wallet: renderCreds, activity: loadActivity }[view] || (() => {}))();
}
window.addEventListener("hashchange", route);

// ---------------- home / health
(async () => {
  const { ok, data } = await api("/api/health");
  health = ok ? data : {};
  const dl = $("health");
  const add = (k, v) => { dl.appendChild(el("dt", k)); dl.appendChild(el("dd", v, "mono")); };
  if (!ok) add("Chain", "unavailable: start it with .\\run.ps1");
  else {
    add("Chain", `connected (chain ID ${data.chain_id}, block ${data.block})`);
    add("Contract", data.contract);
    add("Issuer", `${data.issuer_name} ${data.issuer_address}`);
    if (!$("issuer-address").value) $("issuer-address").value = data.issuer_address;
  }
  route();
})();

// ---------------- admin
async function loadIssuers() {
  const rows = $("issuer-rows");
  rows.replaceChildren();
  if (!adminToken()["X-Admin-Token"]) return rows.appendChild(row("Enter the admin token to load the issuer list."));
  const { ok, data } = await api("/api/admin/issuers", { token: adminToken() });
  if (!ok) return rows.appendChild(row(data.message));
  $("already").hidden = !data.issuers.some((i) => i.active && i.address === health.issuer_address);
  data.issuers.forEach((i) => {
    const btn = el("button", "Deactivate", "small danger");
    btn.hidden = !i.active;
    btn.onclick = () => busy(btn, async () => {
      const r = await api(`/api/admin/issuers/${i.address}/deactivate`, { method: "POST", token: adminToken() });
      r.ok ? show($("admin-out"), "ok", "Issuer deactivated.", [["Transaction", r.data.tx_hash]]) : showError($("admin-out"), r.data);
      loadIssuers();
    });
    rows.appendChild(row(i.name, i.address, i.active ? "trusted" : "deactivated", btn));
  });
}
$("admin-token").addEventListener("change", loadIssuers);
$("register-btn").onclick = () => busy($("register-btn"), async () => {
  const address = $("issuer-address").value.trim();
  if (!/^0x[0-9a-fA-F]{40}$/.test(address)) {
    const hint = /^[0-9a-fA-F]{40,}$/.test(address) ? "This looks like the admin token. Paste it in the token box above." : "Enter 0x followed by 40 hex characters.";
    return show($("admin-out"), "bad", hint);
  }
  const r = await api("/api/admin/issuers", { method: "POST", token: adminToken(), body: { address, name: $("issuer-name").value } });
  r.ok ? show($("admin-out"), "ok", "Issuer registered on-chain.", [["Transaction", r.data.tx_hash]]) : showError($("admin-out"), r.data);
  loadIssuers();
});

// ---------------- issuer
async function loadCredentials() {
  const rows = $("cred-rows");
  rows.replaceChildren();
  if (!issuerToken()["X-Issuer-Token"]) return rows.appendChild(row("Enter the issuer token to load issued credentials."));
  const { ok, data } = await api("/api/issuer/credentials", { token: issuerToken() });
  if (!ok) return rows.appendChild(row(data.message));
  data.credentials.forEach((c) => {
    const btn = el("button", "Revoke", "small danger");
    btn.hidden = c.status !== "Active";
    btn.onclick = () => busy(btn, async () => {
      const r = await api(`/api/issuer/credentials/${c.cred_hash}/revoke`, { method: "POST", token: issuerToken() });
      r.ok ? show($("issue-out"), "ok", "Credential revoked on-chain.", [["Revoke transaction", r.data.tx_hash]]) : showError($("issue-out"), r.data);
      loadCredentials();
    });
    rows.appendChild(row(c.label, c.cred_hash.slice(0, 14) + "...", c.status, btn));
  });
}
$("issuer-token").addEventListener("change", loadCredentials);
$("issue-btn").onclick = () => busy($("issue-btn"), async () => {
  const body = { holder_did: $("holder-did").value.trim(), label: $("label").value, student_id: $("student-id").value,
    programme: $("programme").value, enrollment_status: $("status").value, valid_days: parseInt($("valid-days").value, 10) };
  const r = await api("/api/issuer/credentials", { method: "POST", token: issuerToken(), body });
  if (!r.ok) return showError($("issue-out"), r.data);
  show($("issue-out"), "ok", "Signed and anchored. Give the student this one-time claim code:",
    [["Claim code", r.data.claim_code], ["Credential hash", r.data.credential_hash], ["Anchor transaction", r.data.tx_hash]]);
  loadCredentials();
});

// ---------------- wallet (holder key never leaves the browser)
let wallet = new ethers.Wallet(localStorage.getItem("wallet.key") || ethers.Wallet.createRandom().privateKey);
localStorage.setItem("wallet.key", wallet.privateKey);
const myDid = () => "did:ethr:0x7a69:" + wallet.address;
const creds = () => JSON.parse(localStorage.getItem("wallet.creds") || "[]");
const saveCreds = (list) => localStorage.setItem("wallet.creds", JSON.stringify(list));
$("my-did").textContent = myDid();
$("copy-did").onclick = () => navigator.clipboard.writeText(myDid()).then(() => { $("copy-did").textContent = "Copied"; }, () => {});
let pending = null;

function renderCreds() {
  const list = $("cred-list");
  list.replaceChildren();
  if (!creds().length) list.appendChild(el("p", "No credentials yet. Claim one with a code from the university.", "small"));
  creds().forEach((c) => {
    const s = c.credentialSubject, card = el("div", null, "card");
    card.appendChild(el("b", `${s.institution}: ${s.programme} (${s.enrollmentStatus})`));
    card.appendChild(el("div", `Student ID ${s.studentId}, valid until ${c.validUntil}`, "small"));
    if (s.id !== myDid()) card.appendChild(el("div", "Issued to a different DID", "bad"));
    if (health.issuer_address && !c.issuer.endsWith(health.issuer_address)) card.appendChild(el("div", "From an earlier chain run: claim a new one", "bad"));
    const pre = el("pre", JSON.stringify(c, null, 2));
    pre.hidden = true;
    const btn = el("button", "Details", "small secondary");
    btn.onclick = () => { pre.hidden = !pre.hidden; };
    card.append(btn, pre);
    list.appendChild(card);
  });
}
$("claim-btn").onclick = () => busy($("claim-btn"), async () => {
  const r = await api("/api/wallet/claim", { method: "POST", body: { claim_code: $("claim-code").value } });
  if (!r.ok) return showError($("claim-out"), r.data);
  saveCreds([...creds().filter((c) => c.id !== r.data.credential.id), r.data.credential]);
  show($("claim-out"), "ok", "Credential claimed and stored in this wallet. The server no longer has a copy.");
  renderCreds();
});
$("load-btn").onclick = () => busy($("load-btn"), async () => {
  $("consent").hidden = true;
  const r = await api("/api/verifier/requests/" + encodeURIComponent($("request-id").value.trim()));
  if (!r.ok) return showError($("present-out"), r.data);
  if (r.data.status !== "pending") return show($("present-out"), "bad", `This request is ${r.data.status}. Ask for a new one.`);
  const cred = creds().find((c) => c.credentialSubject.id === myDid());
  if (!cred) return show($("present-out"), "bad", "You have no credential issued to this wallet's DID.");
  pending = { req: r.data, cred };
  $("consent-verifier").textContent = r.data.verifier_name;
  $("consent-claims").replaceChildren(...r.data.requested_claims.map((k) => row(LABELS[k] || k, cred.credentialSubject[k])));
  $("consent").hidden = false;
});
$("cancel-btn").onclick = () => { pending = null; $("consent").hidden = true; show($("present-out"), "", "Cancelled. Nothing was shared."); };
$("share-btn").onclick = () => busy($("share-btn"), async () => {
  const { req, cred } = pending;
  const payload = { credentialHash: cred.proof.credentialHash, holder: myDid(), nonce: req.nonce, requestId: req.request_id, type: "HolderProof" };
  // RFC 8785 for a flat object of ASCII strings = JSON with keys sorted.
  const canonical = "{" + Object.keys(payload).sort().map((k) => JSON.stringify(k) + ":" + JSON.stringify(payload[k])).join(",") + "}";
  const payloadHash = ethers.keccak256(ethers.toUtf8Bytes(canonical));
  const signature = await wallet.signMessage(ethers.getBytes(payloadHash));
  const r = await api("/api/verifier/presentations", { method: "POST", body: {
    type: "StudentPresentation", holder: myDid(), requestId: req.request_id, nonce: req.nonce, verifiableCredential: cred,
    holderProof: { type: "EthereumEip191Signature", payloadHash, signature } } });
  $("consent").hidden = true;
  show($("present-out"), r.data.access === "granted" ? "ok" : "bad", `Verifier answered: ${r.data.access} (${r.data.reason_code})`);
});
$("delete-wallet").onclick = () => {
  if (!confirm("Delete this wallet's key and credentials? There is no recovery.")) return;
  localStorage.removeItem("wallet.key");
  localStorage.removeItem("wallet.creds");
  location.reload();
};

// ---------------- verifier
let poll = null;
function renderDecision(box, d, isCheck) {
  const good = isCheck ? d.credential_valid : d.access === "granted";
  box.hidden = false;
  box.className = "result " + (good ? "ok" : "bad");
  const title = isCheck ? (good ? "Credential checks passed (NOT an access decision)" : "Credential is NOT valid") : (good ? "ACCESS GRANTED" : "ACCESS DENIED");
  box.replaceChildren(el("div", title, "decision"), el("p", `${d.reason_code}: ${d.message}`), checksList(d.checks));
  Object.entries(d.disclosed || {}).forEach(([k, v]) => box.appendChild(el("div", `${LABELS[k] || k}: ${v}`)));
}
$("request-btn").onclick = () => busy($("request-btn"), async () => {
  const claims = [...document.querySelectorAll("#claim-boxes input:checked")].map((i) => i.value);
  const r = await api("/api/verifier/requests", { method: "POST", body: { verifier_name: $("verifier-name").value, requested_claims: claims } });
  if (!r.ok) return showError($("request-out"), r.data);
  show($("request-out"), "", "Give this request ID to the student (5 minutes, one use):", [["Request ID", r.data.request_id]]);
  $("decision").hidden = true;
  clearInterval(poll);
  poll = setInterval(async () => {
    const res = await api(`/api/verifier/requests/${r.data.request_id}/result`);
    if (res.ok && res.data.status === "decided") { clearInterval(poll); renderDecision($("decision"), res.data.result, false); }
  }, 1500);
});
$("check-btn").onclick = () => busy($("check-btn"), async () => {
  const r = await api("/api/verifier/check-credential", { method: "POST", body: $("paste").value });
  renderDecision($("check-out"), r.data, true);
});

// ---------------- activity
async function loadActivity() {
  const rows = $("event-rows");
  const { ok, data } = await api("/api/activity");
  rows.replaceChildren(...(ok ? data.events.slice().reverse().map((e) =>
    row(e.block, e.event, e.issuer, e.credentialHash || e.name || "", e.tx_hash.slice(0, 14) + "...")) : [row(data.message)]));
}
