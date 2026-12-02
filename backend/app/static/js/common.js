"use strict";
// Shared helpers. Every value from the server or a credential is written with textContent,
// never innerHTML, so it can never be interpreted as HTML or script.
const App = (() => {
  function el(tag, opts = {}, ...children) {
    const node = document.createElement(tag);
    if (opts.text !== undefined && opts.text !== null) node.textContent = String(opts.text);
    if (opts.cls) node.className = opts.cls;
    if (opts.attrs) for (const [k, v] of Object.entries(opts.attrs)) node.setAttribute(k, v);
    for (const child of children) if (child) node.appendChild(child);
    return node;
  }

  // Random per-browser id. Only used by the hosted public demo, so each visitor sees and
  // revokes only the credentials issued from their own browser. It is not a secret.
  function demoSession() {
    try {
      let id = localStorage.getItem("didwallet.demoSession");
      if (!id) {
        const bytes = new Uint8Array(18);
        crypto.getRandomValues(bytes);
        id = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
        localStorage.setItem("didwallet.demoSession", id);
      }
      return id;
    } catch (e) {
      return "";
    }
  }

  async function api(path, { method = "GET", body, token, tokenHeader } = {}) {
    const headers = { Accept: "application/json" };
    const session = demoSession();
    if (session) headers["X-Demo-Session"] = session;
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (token) headers[tokenHeader] = token;
    let resp;
    try {
      resp = await fetch(path, {
        method,
        headers,
        body: body === undefined ? undefined : typeof body === "string" ? body : JSON.stringify(body),
      });
    } catch (e) {
      return { ok: false, status: 0, data: { error: "NETWORK", message: "Could not reach the server." } };
    }
    let data;
    try {
      data = await resp.json();
    } catch (e) {
      data = { error: "BAD_RESPONSE", message: "Unexpected server response." };
    }
    return { ok: resp.ok, status: resp.status, data };
  }

  // Shows a result box. rows = [[label, value], ...]
  function showResult(box, kind, title, rows) {
    box.hidden = false;
    box.className = "result " + kind;
    box.replaceChildren(el("strong", { text: title }));
    if (rows && rows.length) {
      const dl = el("dl", { cls: "kv" });
      for (const [k, v] of rows) {
        dl.appendChild(el("dt", { text: k }));
        dl.appendChild(el("dd", { text: v, cls: "mono" }));
      }
      box.appendChild(dl);
    }
  }

  function showError(box, data) {
    showResult(box, "bad", (data && data.message) || "Request failed.", data && data.error ? [["Code", data.error]] : []);
  }

  function renderChecks(checks) {
    const list = el("ul", { cls: "checks" });
    for (const c of checks || []) {
      list.appendChild(el("li", { cls: c.status, text: c.label + (c.detail ? " — " + c.detail : "") }));
    }
    return list;
  }

  // Token kept only in sessionStorage for this tab.
  function tokenInput(id, storageKey) {
    const input = document.getElementById(id);
    input.value = sessionStorage.getItem(storageKey) || "";
    input.addEventListener("input", () => sessionStorage.setItem(storageKey, input.value.trim()));
    return () => input.value.trim();
  }

  function short(value, n = 10) {
    if (!value) return "";
    return value.length > n + 6 ? value.slice(0, n) + "…" + value.slice(-4) : value;
  }

  function fmtTime(seconds) {
    return seconds ? new Date(seconds * 1000).toLocaleString() : "";
  }

  async function busy(button, fn) {
    button.disabled = true;
    try {
      return await fn();
    } finally {
      button.disabled = false;
    }
  }

  // Server info (chain, issuer address, public-demo flag), fetched once per page.
  const ready = api("/api/health").then(({ ok, data }) => {
    const info = ok ? data : {};
    if (info.public_demo) document.body.classList.add("public-demo");
    return info;
  });
  const isPublic = () => document.body.classList.contains("public-demo");

  return { el, api, showResult, showError, renderChecks, tokenInput, short, fmtTime, busy, ready, isPublic };
})();
