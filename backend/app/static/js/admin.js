"use strict";
(() => {
  const token = App.tokenInput("token", "adminToken");
  const H = "X-Admin-Token";
  const form = document.getElementById("register-form");
  const addressInput = document.getElementById("issuer-address");
  const nameInput = document.getElementById("issuer-name");
  const result = document.getElementById("register-result");
  const rows = document.getElementById("issuer-rows");
  const empty = document.getElementById("issuers-empty");

  App.api("/api/health").then(({ ok, data }) => {
    if (!ok) return;
    document.getElementById("issuer-hint").textContent =
      "The backend's issuer key (" + data.issuer_name + ") has address " + data.issuer_address + ".";
    if (!addressInput.value) addressInput.value = data.issuer_address;
  });

  async function refresh() {
    rows.replaceChildren();
    if (!token() && !App.isPublic()) {
      empty.textContent = "Enter the admin API token above to load the issuer list.";
      return;
    }
    const { ok, data } = await App.api("/api/admin/issuers", { token: token(), tokenHeader: H });
    if (!ok) {
      empty.textContent = data.message || "Could not load issuers.";
      return;
    }
    empty.textContent = data.issuers.length ? "" : "No issuers registered yet.";
    for (const i of data.issuers) {
      const tr = App.el("tr");
      tr.appendChild(App.el("td", { text: i.name }));
      tr.appendChild(App.el("td", { text: i.address, cls: "mono" }));
      tr.appendChild(App.el("td", {}, App.el("span", { cls: "badge " + (i.active ? "ok" : "bad"), text: i.active ? "trusted" : "deactivated" })));
      const td = App.el("td");
      if (i.active) {
        const btn = App.el("button", { cls: "small danger", text: "Deactivate", attrs: { type: "button" } });
        btn.addEventListener("click", () =>
          App.busy(btn, async () => {
            const r = await App.api("/api/admin/issuers/" + encodeURIComponent(i.address) + "/deactivate", {
              method: "POST", token: token(), tokenHeader: H,
            });
            if (r.ok) App.showResult(result, "ok", "Issuer deactivated.", [["Address", r.data.address], ["Transaction", r.data.tx_hash]]);
            else App.showError(result, r.data);
            refresh();
          }),
        );
        td.appendChild(btn);
      }
      tr.appendChild(td);
      rows.appendChild(tr);
    }
  }

  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    App.busy(document.getElementById("register-btn"), async () => {
      const r = await App.api("/api/admin/issuers", {
        method: "POST", token: token(), tokenHeader: H,
        body: { address: addressInput.value.trim(), name: nameInput.value.trim() },
      });
      if (r.ok) App.showResult(result, "ok", "Issuer registered on-chain.", [["Organisation", r.data.name], ["Address", r.data.address], ["Transaction", r.data.tx_hash]]);
      else App.showError(result, r.data);
      refresh();
    });
  });

  document.getElementById("refresh").addEventListener("click", refresh);
  document.getElementById("token").addEventListener("change", refresh);
  App.ready.then(refresh);
})();
