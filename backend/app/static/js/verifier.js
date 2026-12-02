"use strict";
(() => {
  const CLAIM_LABELS = { studentId: "Student ID", institution: "Institution", programme: "Programme", enrollmentStatus: "Enrolment status" };
  let pollTimer = null;
  let currentRequest = null;

  function renderDecision(result) {
    const box = document.getElementById("decision");
    document.getElementById("decision-empty").hidden = true;
    const granted = result.access === "granted";
    box.hidden = false;
    box.className = "result " + (granted ? "ok" : "bad");
    box.replaceChildren(
      App.el("div", { cls: "decision", text: granted ? "ACCESS GRANTED" : "ACCESS DENIED", attrs: { id: "decision-text" } }),
      App.el("p", {}, App.el("strong", { text: result.reason_code, attrs: { id: "reason-code" } }), App.el("span", { text: " — " + result.message })),
    );
    box.appendChild(App.renderChecks(result.checks));
    const claims = Object.entries(result.disclosed || {});
    if (claims.length) {
      box.appendChild(App.el("h3", { text: "Disclosed claims (only what was requested)" }));
      const dl = App.el("dl", { cls: "kv", attrs: { id: "disclosed" } });
      for (const [k, v] of claims) {
        dl.appendChild(App.el("dt", { text: CLAIM_LABELS[k] || k }));
        dl.appendChild(App.el("dd", { text: v }));
      }
      box.appendChild(dl);
    }
  }

  async function poll() {
    if (!currentRequest) return;
    const { ok, data } = await App.api("/api/verifier/requests/" + encodeURIComponent(currentRequest) + "/result");
    const status = document.getElementById("request-status");
    if (!ok) {
      status.textContent = data.message || "Request not found.";
      return stopPolling();
    }
    if (data.status === "decided") {
      renderDecision(data.result);
      status.textContent = "Presentation received.";
      return stopPolling();
    }
    if (data.status === "expired") {
      status.textContent = "This request expired. Create a new one.";
      return stopPolling();
    }
  }
  function stopPolling() {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = null;
  }

  document.getElementById("request-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    App.busy(document.getElementById("create-request-btn"), async () => {
      const claims = [...document.querySelectorAll("#claim-boxes input:checked")].map((i) => i.value);
      const r = await App.api("/api/verifier/requests", {
        method: "POST",
        body: { verifier_name: document.getElementById("verifier-name").value.trim(), requested_claims: claims },
      });
      const out = document.getElementById("request-out");
      if (!r.ok) {
        App.showError(out, r.data);
        return;
      }
      out.hidden = false;
      out.className = "result info";
      currentRequest = r.data.request_id;
      // Keep the request in the address so the page can be reopened and still show the decision.
      history.replaceState(null, "", "#" + r.data.request_id);
      document.getElementById("request-id").textContent = r.data.request_id;
      document.getElementById("request-status").textContent =
        "Waiting for the student to present " + r.data.requested_claims.map((c) => CLAIM_LABELS[c] || c).join(", ") + "…";
      document.getElementById("decision").hidden = true;
      document.getElementById("decision-empty").hidden = false;
      stopPolling();
      pollTimer = setInterval(poll, 1500);
    });
  });

  // Reopened as /verifier#req_…: show that request again and wait for (or show) its decision.
  const fromHash = decodeURIComponent(location.hash.slice(1));
  if (/^req_[A-Za-z0-9_-]{8,40}$/.test(fromHash)) {
    currentRequest = fromHash;
    const out = document.getElementById("request-out");
    out.hidden = false;
    document.getElementById("request-id").textContent = fromHash;
    document.getElementById("request-status").textContent = "Waiting for the student to present…";
    pollTimer = setInterval(poll, 1500);
    poll();
  }

  document.getElementById("copy-request").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(document.getElementById("request-id").textContent);
      document.getElementById("copy-request").textContent = "Copied";
    } catch (e) { /* select manually */ }
  });

  document.getElementById("check-btn").addEventListener("click", () => {
    App.busy(document.getElementById("check-btn"), async () => {
      const box = document.getElementById("check-out");
      const r = await App.api("/api/verifier/check-credential", { method: "POST", body: document.getElementById("paste").value });
      const d = r.data || {};
      box.hidden = false;
      box.className = "result " + (d.credential_valid ? "info" : "bad");
      box.replaceChildren(
        App.el("strong", { text: d.credential_valid ? "Credential checks passed (NOT an access decision)" : "Credential is NOT valid", attrs: { id: "check-title" } }),
        App.el("p", {}, App.el("strong", { text: d.reason_code || d.error || "", attrs: { id: "check-code" } }), App.el("span", { text: " — " + (d.message || "") })),
      );
      box.appendChild(App.renderChecks(d.checks));
      if (d.note) box.appendChild(App.el("p", { cls: "hint", text: d.note }));
    });
  });
})();
