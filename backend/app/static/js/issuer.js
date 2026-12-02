"use strict";
(() => {
  const token = App.tokenInput("token", "issuerToken");
  const H = "X-Issuer-Token";
  const result = document.getElementById("issue-result");
  const rows = document.getElementById("cred-rows");
  const empty = document.getElementById("creds-empty");
  const val = (id) => document.getElementById(id).value.trim();

  async function refresh() {
    rows.replaceChildren();
    if (!token() && !App.isPublic()) {
      empty.textContent = "Enter the issuer API token above to load issued credentials.";
      return;
    }
    const { ok, data } = await App.api("/api/issuer/credentials", { token: token(), tokenHeader: H });
    if (!ok) {
      empty.textContent = data.message || "Could not load credentials.";
      return;
    }
    empty.textContent = data.credentials.length ? "" : "No credentials issued yet.";
    for (const c of data.credentials) {
      const tr = App.el("tr");
      tr.appendChild(App.el("td", { text: c.label }));
      tr.appendChild(App.el("td", { text: App.short(c.credential_hash, 12), cls: "mono", attrs: { title: c.credential_hash } }));
      tr.appendChild(App.el("td", { text: App.short(c.holder_did, 24), cls: "mono", attrs: { title: c.holder_did } }));
      const active = c.status === "Active";
      tr.appendChild(App.el("td", {}, App.el("span", { cls: "badge " + (active ? "ok" : "bad"), text: c.status })));
      const td = App.el("td");
      if (active) {
        const btn = App.el("button", { cls: "small danger", text: "Revoke", attrs: { type: "button", "data-hash": c.credential_hash } });
        btn.addEventListener("click", () =>
          App.busy(btn, async () => {
            const r = await App.api("/api/issuer/credentials/" + c.credential_hash + "/revoke", { method: "POST", token: token(), tokenHeader: H });
            if (r.ok) App.showResult(result, "info", "Credential revoked on-chain.", [["Credential hash", r.data.credential_hash], ["Revoke transaction", r.data.tx_hash]]);
            else App.showError(result, r.data);
            refresh();
          }),
        );
        td.appendChild(btn);
      } else if (c.revoke_tx_hash) {
        td.appendChild(App.el("span", { cls: "hint mono", text: "tx " + App.short(c.revoke_tx_hash, 10), attrs: { title: c.revoke_tx_hash } }));
      }
      tr.appendChild(td);
      rows.appendChild(tr);
    }
  }

  document.getElementById("issue-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    App.busy(document.getElementById("issue-btn"), async () => {
      const r = await App.api("/api/issuer/credentials", {
        method: "POST", token: token(), tokenHeader: H,
        body: {
          holder_did: val("holder-did"),
          label: val("label"),
          student_id: val("student-id"),
          programme: val("programme"),
          enrollment_status: val("status"),
          valid_days: parseInt(val("valid-days"), 10),
        },
      });
      if (!r.ok) {
        App.showError(result, r.data);
        return;
      }
      result.hidden = false;
      result.className = "result ok";
      result.replaceChildren(
        App.el("strong", { text: "Credential signed and anchored. Give the student this one-time claim code:" }),
        App.el("div", { cls: "big-code", text: r.data.claim_code, attrs: { id: "claim-code-out" } }),
      );
      const dl = App.el("dl", { cls: "kv" });
      for (const [k, v] of [["Expires", App.fmtTime(r.data.expires_at)], ["Credential hash", r.data.credential_hash], ["Anchor transaction", r.data.tx_hash]]) {
        dl.appendChild(App.el("dt", { text: k }));
        dl.appendChild(App.el("dd", { text: v, cls: "mono" }));
      }
      result.appendChild(dl);
      refresh();
    });
  });

  document.getElementById("refresh").addEventListener("click", refresh);
  document.getElementById("token").addEventListener("change", refresh);
  App.ready.then(refresh);
})();
