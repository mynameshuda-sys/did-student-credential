"use strict";
(() => {
  const LABELS = {
    IssuerRegistered: "Issuer registered",
    IssuerDeactivated: "Issuer deactivated",
    CredentialIssued: "Credential issued",
    CredentialRevoked: "Credential revoked",
  };

  async function refresh() {
    const rows = document.getElementById("event-rows");
    const empty = document.getElementById("events-empty");
    const { ok, data } = await App.api("/api/activity");
    rows.replaceChildren();
    if (!ok) {
      empty.textContent = data.message || "Could not load events.";
      return;
    }
    empty.textContent = data.events.length ? "" : "No events yet.";
    for (const e of data.events.slice().reverse()) {
      const tr = App.el("tr", { attrs: { "data-event": e.event } });
      tr.appendChild(App.el("td", { text: e.block }));
      tr.appendChild(App.el("td", {}, App.el("span", { cls: "badge " + (e.event.includes("Revoked") || e.event.includes("Deactivated") ? "bad" : "ok"), text: LABELS[e.event] || e.event })));
      tr.appendChild(App.el("td", { text: e.issuer || "", cls: "mono" }));
      tr.appendChild(App.el("td", { text: e.credential_hash || e.name || "", cls: "mono" }));
      tr.appendChild(App.el("td", { text: App.short(e.tx_hash, 12), cls: "mono", attrs: { title: e.tx_hash } }));
      rows.appendChild(tr);
    }
  }

  document.getElementById("refresh").addEventListener("click", refresh);
  refresh();
})();
