"use strict";
(async () => {
  const box = document.getElementById("health");
  const { ok, data } = await App.api("/api/health");
  box.replaceChildren();
  const add = (k, v) => {
    box.appendChild(App.el("dt", { text: k }));
    box.appendChild(App.el("dd", { text: v, cls: "mono" }));
  };
  if (!ok) {
    add("Chain", "unavailable — " + (data.message || "start the local chain and deploy (scripts\\dev-up.ps1)"));
    return;
  }
  add("Chain", "connected (chain ID " + data.chain_id + ", block " + data.block + ")");
  add("Contract", data.contract);
  add("Admin address", data.admin_address);
  add("Issuer address", data.issuer_address + " (" + data.issuer_name + ")");
})();
