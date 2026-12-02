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

  const ADDRESS_RE = /^0x[0-9a-fA-F]{40}$/;
  const fillBtn = document.getElementById("fill-address");
  const already = document.getElementById("already-registered");
  let issuerAddress = "";

  App.ready.then((info) => {
    if (!info.issuer_address) return;
    issuerAddress = info.issuer_address;
    document.getElementById("issuer-hint").textContent =
      "The backend's issuer key (" + info.issuer_name + ") has address " + info.issuer_address + ".";
    if (!addressInput.value) addressInput.value = issuerAddress;
    fillBtn.hidden = false;
  });
  fillBtn.addEventListener("click", () => {
    addressInput.value = issuerAddress;
    result.hidden = true;
  });

  // Explains the most common mistake (a token pasted into the address box) before calling the server.
  function addressProblem(value) {
    if (ADDRESS_RE.test(value)) return null;
    if (value && (value === token() || /^[0-9a-fA-F]{40,}$/.test(value))) {
      return "This looks like the admin token, not an address. Paste the token in the \"Admin API token\" box at the top. The issuer address starts with 0x (use the button below the box).";
    }
    return "Enter an Ethereum address: 0x followed by 40 letters and digits, for example " + (issuerAddress || "0x7099…79C8") + ".";
  }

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
    const demoTrusted = data.issuers.some((i) => i.active && issuerAddress && i.address.toLowerCase() === issuerAddress.toLowerCase());
    already.hidden = !demoTrusted;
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
    const problem = addressProblem(addressInput.value.trim());
    if (problem) {
      App.showResult(result, "bad", problem, [["Code", "INVALID_INPUT"]]);
      return;
    }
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
