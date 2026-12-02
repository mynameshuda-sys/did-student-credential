"use strict";
// Student wallet. The holder key and credentials live ONLY in this browser's localStorage
// (unencrypted, demo only). The key is never sent to the server; only signatures are.
(() => {
  const KEY_STORE = "didwallet.privateKey";
  const CRED_STORE = "didwallet.credentials";
  const DID_PREFIX = "did:ethr:0x7a69:";
  const CLAIM_LABELS = { studentId: "Student ID", institution: "Institution", programme: "Programme", enrollmentStatus: "Enrolment status" };

  let wallet;
  let pendingRequest = null;
  let serverIssuer = null; // this server's issuer address, to spot credentials from an earlier run

  // ----- identity ----------------------------------------------------------
  function loadWallet() {
    let pk = localStorage.getItem(KEY_STORE);
    if (!pk) {
      pk = ethers.Wallet.createRandom().privateKey;
      localStorage.setItem(KEY_STORE, pk);
    }
    wallet = new ethers.Wallet(pk);
  }
  const myDid = () => DID_PREFIX + wallet.address;

  // ----- credential storage --------------------------------------------------
  function loadCreds() {
    try {
      const list = JSON.parse(localStorage.getItem(CRED_STORE) || "[]");
      return Array.isArray(list) ? list : [];
    } catch (e) {
      return [];
    }
  }
  function saveCreds(list) {
    localStorage.setItem(CRED_STORE, JSON.stringify(list));
  }
  const subjectOf = (c) => (c && c.credentialSubject) || {};
  const hashOf = (c) => (c && c.proof && c.proof.credentialHash) || "";

  function renderCreds() {
    const list = document.getElementById("cred-list");
    const creds = loadCreds();
    list.replaceChildren();
    document.getElementById("cred-empty").textContent = creds.length ? "" : "No credentials yet. Claim one with a code from the university.";
    creds.forEach((c, idx) => {
      const s = subjectOf(c);
      const mine = s.id === myDid();
      const card = App.el("div", { cls: "card", attrs: { "data-cred-hash": hashOf(c) } });
      card.appendChild(App.el("p", { cls: "title", text: s.institution + " — " + s.programme }));
      card.appendChild(App.el("p", {}, App.el("span", { cls: "badge ok", text: s.enrollmentStatus })));
      const dl = App.el("dl", { cls: "kv" });
      for (const [k, v] of [["Student ID", s.studentId], ["Valid until", c.validUntil], ["Issuer", App.short(c.issuer, 26)], ["Hash", App.short(hashOf(c), 12)]]) {
        dl.appendChild(App.el("dt", { text: k }));
        dl.appendChild(App.el("dd", { text: v, cls: "mono" }));
      }
      card.appendChild(dl);
      if (!mine) card.appendChild(App.el("p", { cls: "badge bad", text: "issued to a different DID" }));
      const issuerAddress = String(c.issuer || "").split(":").pop().toLowerCase();
      if (serverIssuer && issuerAddress !== serverIssuer) {
        card.appendChild(App.el("p", { cls: "badge bad", text: "from an earlier demo run (the server has restarted); claim a new credential" }));
      }
      const details = App.el("pre", { cls: "json", text: JSON.stringify(c, null, 2) });
      details.hidden = true;
      const toggle = App.el("button", { cls: "small secondary", text: "Details", attrs: { type: "button" } });
      toggle.addEventListener("click", () => { details.hidden = !details.hidden; });
      const remove = App.el("button", { cls: "small secondary", text: "Remove", attrs: { type: "button" } });
      remove.addEventListener("click", () => {
        if (!confirm("Remove this credential from the wallet?")) return;
        const all = loadCreds();
        all.splice(idx, 1);
        saveCreds(all);
        renderCreds();
      });
      card.appendChild(App.el("div", { cls: "row" }, toggle, remove));
      card.appendChild(details);
      list.appendChild(card);
    });
  }

  // ----- claim ---------------------------------------------------------------
  document.getElementById("claim-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const box = document.getElementById("claim-result");
    App.busy(document.getElementById("claim-btn"), async () => {
      const code = document.getElementById("claim-code").value.trim();
      const r = await App.api("/api/wallet/claim", { method: "POST", body: { claim_code: code } });
      if (!r.ok) {
        App.showError(box, r.data);
        return;
      }
      const cred = r.data.credential;
      const creds = loadCreds().filter((c) => c.id !== cred.id);
      creds.push(cred);
      saveCreds(creds);
      document.getElementById("claim-code").value = "";
      const mine = subjectOf(cred).id === myDid();
      App.showResult(box, mine ? "ok" : "bad",
        mine ? "Credential claimed and stored in this wallet. The server no longer has a copy."
             : "Claimed, but this credential was issued to a different DID than this wallet.",
        [["Credential hash", hashOf(cred)]]);
      renderCreds();
    });
  });

  // ----- presentation ----------------------------------------------------------
  // RFC 8785 (JCS) for a FLAT object whose values are ASCII strings equals JSON.stringify
  // with keys sorted by UTF-16 code units (Array.prototype.sort default). See docs/data-model.md.
  function canonicalFlat(obj) {
    return "{" + Object.keys(obj).sort().map((k) => JSON.stringify(k) + ":" + JSON.stringify(obj[k])).join(",") + "}";
  }

  function fillConsent() {
    const req = pendingRequest;
    const select = document.getElementById("consent-cred");
    const cred = loadCreds().find((c) => c.id === select.value);
    const tbody = document.getElementById("consent-claims");
    tbody.replaceChildren();
    for (const claim of req.requested_claims) {
      const tr = App.el("tr");
      tr.appendChild(App.el("td", { text: CLAIM_LABELS[claim] || claim }));
      tr.appendChild(App.el("td", { text: cred ? subjectOf(cred)[claim] : "(no credential selected)" }));
      tbody.appendChild(tr);
    }
  }

  document.getElementById("request-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const box = document.getElementById("present-result");
    const consent = document.getElementById("consent");
    App.busy(document.getElementById("load-request-btn"), async () => {
      box.hidden = true;
      consent.hidden = true;
      const id = document.getElementById("request-id").value.trim();
      const r = await App.api("/api/verifier/requests/" + encodeURIComponent(id));
      if (!r.ok) {
        App.showError(box, r.data);
        return;
      }
      if (r.data.status !== "pending") {
        App.showResult(box, "bad", "This request is " + r.data.status + ". Ask the verifier for a new one.", []);
        return;
      }
      const mine = loadCreds().filter((c) => subjectOf(c).id === myDid());
      if (!mine.length) {
        App.showResult(box, "bad", "You have no credential issued to this wallet's DID.", []);
        return;
      }
      pendingRequest = r.data;
      document.getElementById("consent-verifier").textContent = r.data.verifier_name;
      const select = document.getElementById("consent-cred");
      select.replaceChildren();
      for (const c of mine) {
        const s = subjectOf(c);
        select.appendChild(App.el("option", { text: s.institution + " — " + s.programme + " (" + App.short(hashOf(c), 10) + ")", attrs: { value: c.id } }));
      }
      select.onchange = fillConsent;
      fillConsent();
      consent.hidden = false;
    });
  });

  document.getElementById("cancel-btn").addEventListener("click", () => {
    pendingRequest = null;
    document.getElementById("consent").hidden = true;
    App.showResult(document.getElementById("present-result"), "info", "Cancelled. Nothing was shared.", []);
  });

  document.getElementById("share-btn").addEventListener("click", () => {
    const box = document.getElementById("present-result");
    App.busy(document.getElementById("share-btn"), async () => {
      const req = pendingRequest;
      const cred = loadCreds().find((c) => c.id === document.getElementById("consent-cred").value);
      if (!req || !cred) return;
      const payload = {
        credentialHash: hashOf(cred),
        holder: myDid(),
        nonce: req.nonce,
        requestId: req.request_id,
        type: "HolderProof",
      };
      const payloadHash = ethers.keccak256(ethers.toUtf8Bytes(canonicalFlat(payload)));
      const signature = await wallet.signMessage(ethers.getBytes(payloadHash));
      const presentation = {
        type: "StudentPresentation",
        holder: myDid(),
        requestId: req.request_id,
        nonce: req.nonce,
        verifiableCredential: cred,
        holderProof: { type: "EthereumEip191Signature", payloadHash, signature },
      };
      const r = await App.api("/api/verifier/presentations", { method: "POST", body: presentation });
      document.getElementById("consent").hidden = true;
      pendingRequest = null;
      const d = r.data || {};
      const granted = d.access === "granted";
      App.showResult(box, granted ? "ok" : "bad", granted ? "Presented. The verifier granted access." : "Presented. The verifier denied access.",
        [["Reason", (d.reason_code || d.error || "") + " — " + (d.message || "")]]);
    });
  });

  // ----- identity UI -------------------------------------------------------------
  document.getElementById("copy-did").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(myDid());
      document.getElementById("copy-did").textContent = "Copied";
    } catch (e) {
      document.getElementById("copy-did").textContent = "Select and copy manually";
    }
  });

  document.getElementById("delete-wallet").addEventListener("click", () => {
    if (!confirm("Delete this wallet's key and all credentials from this browser? There is no recovery.")) return;
    localStorage.removeItem(KEY_STORE);
    localStorage.removeItem(CRED_STORE);
    location.reload();
  });

  loadWallet();
  document.getElementById("my-did").textContent = myDid();
  renderCreds();
  App.ready.then((info) => {
    if (info.issuer_address) {
      serverIssuer = info.issuer_address.toLowerCase();
      renderCreds();
    }
  });
})();
