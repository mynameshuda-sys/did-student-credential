"""Phase 7 test matrix T1-T15 (project guide section 7 plus extra security cases).

Each test records test_id / description / expected / actual as JUnit properties, which
scripts/make_test_report.py turns into docs/test-report.md.
"""
from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta, timezone

import pytest
from eth_account import Account
from web3 import Web3
from web3.exceptions import ContractLogicError

from backend.app import create_app

from .conftest import (
    ADMIN_TOKEN, ISSUER_TOKEN, Holder, claim_via_api, deploy_registry, free_port, issue_via_api, new_key,
    start_node, stop_node,
)
from .test_verification import new_request, present, signed_credential


def record(rp, test_id, description, expected, actual):
    rp("test_id", test_id)
    rp("description", description)
    rp("expected", expected)
    rp("actual", actual)


def issued(client):
    holder = Holder()
    data = issue_via_api(client, holder.did)
    return holder, claim_via_api(client, data["claim_code"])


def revert_name(chain_env, exc: ContractLogicError) -> str:
    data = exc.data if isinstance(exc.data, str) else ""
    for item in chain_env.abi:
        if item.get("type") == "error":
            sig = f"{item['name']}({','.join(i['type'] for i in item['inputs'])})"
            if data.lower().startswith(Web3.to_hex(Web3.keccak(text=sig)[:4])):
                return item["name"]
    return "unknown"


def test_T01_valid_credential_granted(client, record_property):
    holder, cred = issued(client)
    r = present(client, holder.present(cred, new_request(client)))
    record(record_property, "T1", "Valid credential from a trusted issuer", "access granted (OK)", f"{r['access']} ({r['reason_code']})")
    assert r["access"] == "granted" and r["reason_code"] == "OK"


def test_T02_modified_after_signing(client, record_property):
    holder, cred = issued(client)
    bad = copy.deepcopy(cred)
    bad["credentialSubject"]["enrollmentStatus"] = "graduated"
    r = present(client, holder.present(bad, new_request(client)))
    record(record_property, "T2", "Content changed after signing", "denied, BAD_SIGNATURE", f"{r['access']}, {r['reason_code']}")
    assert r["access"] == "denied" and r["reason_code"] == "BAD_SIGNATURE"


def test_T03_unregistered_signing_key(client, chain_env, record_property):
    holder = Holder()
    cred = signed_credential(chain_env, holder, issuer_key=new_key(), anchor=False)
    r = present(client, holder.present(cred, new_request(client)))
    record(record_property, "T3", "Credential signed by an unregistered key", "denied, UNTRUSTED_ISSUER", f"{r['access']}, {r['reason_code']}")
    assert r["access"] == "denied" and r["reason_code"] == "UNTRUSTED_ISSUER"


def test_T04_revoked_by_issuer(client, record_property):
    holder, cred = issued(client)
    h = cred["proof"]["credentialHash"]
    rv = client.post(f"/api/issuer/credentials/{h}/revoke", headers={"X-Issuer-Token": ISSUER_TOKEN}).get_json()
    r = present(client, holder.present(cred, new_request(client)))
    record(record_property, "T4", "Credential revoked by its issuer", "denied, REVOKED (revoke tx captured)",
           f"{r['access']}, {r['reason_code']} (revoke tx {rv['tx_hash']})")
    assert rv["tx_hash"].startswith("0x") and len(rv["tx_hash"]) == 66
    assert r["access"] == "denied" and r["reason_code"] == "REVOKED"


def test_T05_unauthorized_revoke_reverts(client, chain_env, tmp_path, record_property):
    _, cred = issued(client)
    h = bytes.fromhex(cred["proof"]["credentialHash"][2:])
    # (a) raw transaction from an unrelated account
    with pytest.raises(ContractLogicError) as exc:
        chain_env.call(chain_env.stranger_key, "revokeCredential", h)
    raw_error = revert_name(chain_env, exc.value)
    # (b) through the backend, configured with a DIFFERENT trusted issuer's key
    other_address = Account.from_key(chain_env.other_issuer_key).address
    if not chain_env.registry().functions.isTrustedIssuer(other_address).call():
        chain_env.register_issuer(chain_env.other_issuer_key, "Other University")
    other_app = create_app(chain_env.config(tmp_path / "other", ISSUER_PRIVATE_KEY=chain_env.other_issuer_key))
    resp = other_app.test_client().post(f"/api/issuer/credentials/{cred['proof']['credentialHash']}/revoke", headers={"X-Issuer-Token": ISSUER_TOKEN})
    status = chain_env.registry().functions.getCredentialStatus(h).call()[0]
    record(record_property, "T5", "Unauthorized account tries to revoke", "transaction reverts; status stays Active",
           f"reverted with {raw_error}; backend {resp.status_code} {resp.get_json()['error']}; status {['None','Active','Revoked'][status]}")
    assert raw_error == "NotCredentialIssuer"
    assert resp.status_code == 403 and resp.get_json()["error"] == "NOT_CREDENTIAL_ISSUER"
    assert status == 1


def test_T06_unauthorized_register_reverts(chain_env, tmp_path, record_property):
    target = Account.from_key(new_key()).address
    with pytest.raises(ContractLogicError) as exc:
        chain_env.call(chain_env.stranger_key, "registerIssuer", target, "Fake University")
    raw_error = revert_name(chain_env, exc.value)
    rogue_app = create_app(chain_env.config(tmp_path, ADMIN_PRIVATE_KEY=chain_env.stranger_key))
    resp = rogue_app.test_client().post("/api/admin/issuers", json={"address": target, "name": "Fake University"}, headers={"X-Admin-Token": ADMIN_TOKEN})
    trusted = chain_env.registry().functions.isTrustedIssuer(target).call()
    record(record_property, "T6", "Unauthorized account tries to register an issuer", "transaction reverts; issuer not trusted",
           f"reverted with {raw_error}; backend {resp.status_code} {resp.get_json()['error']}; trusted={trusted}")
    assert raw_error == "OwnableUnauthorizedAccount"
    assert resp.status_code == 403 and not trusted


@pytest.mark.parametrize("variant", ["no_credential", "incomplete"])
def test_T07_missing_or_incomplete(client, variant, record_property):
    holder, cred = issued(client)
    req = new_request(client)
    if variant == "no_credential":
        pres = {"type": "StudentPresentation", "holder": holder.did, "requestId": req["request_id"], "nonce": req["nonce"]}
        expected = "MISSING_CREDENTIAL"
    else:
        bad = copy.deepcopy(cred)
        del bad["credentialSubject"]["enrollmentStatus"]
        pres = holder.present(bad, req)
        expected = "SCHEMA_INVALID"
    r = present(client, pres)
    record(record_property, "T7", f"No credential / incomplete presentation ({variant})", f"denied, {expected}", f"{r['access']}, {r['reason_code']}")
    assert r["access"] == "denied" and r["reason_code"] == expected


def test_T08_no_personal_data_on_chain_or_in_logs(chain_env, tmp_path, record_property, caplog):
    """Issue, claim, present and revoke a credential with unmistakable values, then scan everything."""
    caplog.set_level("DEBUG")
    app = create_app(chain_env.config(tmp_path))
    client = app.test_client()
    holder = Holder()
    markers = ["PIISCAN-12345", "PIISCAN Programme Zeta"]
    data = issue_via_api(client, holder.did, student_id=markers[0], programme=markers[1])
    cred = claim_via_api(client, data["claim_code"])
    present(client, holder.present(cred, new_request(client, ("studentId", "programme"))))
    client.post(f"/api/issuer/credentials/{data['credential_hash']}/revoke", headers={"X-Issuer-Token": ISSUER_TOKEN})

    def scan(values: list[str]) -> list[str]:
        needles = []
        for m in values:
            needles += [m.lower(), m.encode().hex()]
        w3 = chain_env.w3
        found = []
        for n in range(w3.eth.block_number + 1):
            block = w3.eth.get_block(n, full_transactions=True)
            for tx in block["transactions"]:
                text = Web3.to_hex(tx["input"]).lower()
                found += [f"block {n} tx input" for nd in needles if nd in text]
        for log in w3.eth.get_logs({"fromBlock": 0, "toBlock": "latest"}):
            text = (Web3.to_hex(log["data"]) + "".join(Web3.to_hex(t) for t in log["topics"])).lower()
            found += [f"log in block {log['blockNumber']}" for nd in needles if nd in text]
        with app.app_context():
            from backend.app import db
            audit = json.dumps([dict(r) for r in db.get_db().execute("SELECT * FROM audit_log").fetchall()]).lower()
        found += ["audit_log" for nd in needles if nd in audit]
        found += ["application log" for nd in needles if nd in caplog.text.lower()]
        return found

    hits = scan(markers)
    # Positive control: the issuer organisation name IS meant to be on-chain, so the same
    # scanner must find it. This proves the scan can detect data and is not silently blind.
    control = scan(["Demo University"])
    blocks = chain_env.w3.eth.block_number + 1
    record(record_property, "T8", "Sensitive-data check (chain blocks, tx inputs, event logs, audit_log, app log)",
           "marker values found nowhere (positive control found)",
           f"scanned {blocks} blocks; marker hits: {hits or 'none'}; control hits: {len(control)}")
    assert control, "scanner failed its positive control"
    assert hits == []


def test_T09_expired(client, chain_env, record_property):
    holder = Holder()
    past = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=400)
    cred = signed_credential(chain_env, holder, valid_from=past, valid_until=past + timedelta(days=30))
    r = present(client, holder.present(cred, new_request(client)))
    record(record_property, "T9", "Expired credential", "denied, EXPIRED", f"{r['access']}, {r['reason_code']}")
    assert r["access"] == "denied" and r["reason_code"] == "EXPIRED"


def test_T10_issuer_deactivated_after_issuing(chain_env, tmp_path, record_property):
    issuer_key = new_key()
    chain_env.fund(issuer_key)
    chain_env.register_issuer(issuer_key, "Short-lived University")
    app = create_app(chain_env.config(tmp_path, ISSUER_PRIVATE_KEY=issuer_key))
    client = app.test_client()
    holder, cred = issued(client)
    before = present(client, holder.present(cred, new_request(client)))
    resp = client.post(f"/api/admin/issuers/{Account.from_key(issuer_key).address}/deactivate", headers={"X-Admin-Token": ADMIN_TOKEN})
    after = present(client, holder.present(cred, new_request(client)))
    record(record_property, "T10", "Issuer deactivated after issuing", "granted before; denied UNTRUSTED_ISSUER after",
           f"before: {before['access']}; deactivate {resp.status_code}; after: {after['access']}, {after['reason_code']}")
    assert before["access"] == "granted" and resp.status_code == 200
    assert after["access"] == "denied" and after["reason_code"] == "UNTRUSTED_ISSUER"


def test_T11_replay(client, record_property):
    holder, cred = issued(client)
    pres = holder.present(cred, new_request(client))
    first = present(client, pres)
    second = present(client, pres)
    record(record_property, "T11", "Same presentation submitted twice", "first granted; second denied REQUEST_REPLAYED",
           f"first {first['access']}; second {second['access']}, {second['reason_code']}")
    assert first["access"] == "granted"
    assert second["access"] == "denied" and second["reason_code"] == "REQUEST_REPLAYED"


def test_T12_different_holder_key(client, record_property):
    holder, cred = issued(client)
    r = present(client, holder.present(cred, new_request(client), signing_key=Holder().key))
    record(record_property, "T12", "Presentation signed by a different holder key", "denied, HOLDER_MISMATCH", f"{r['access']}, {r['reason_code']}")
    assert r["access"] == "denied" and r["reason_code"] == "HOLDER_MISMATCH"


def test_T13_signed_but_not_anchored(client, chain_env, record_property):
    holder = Holder()
    cred = signed_credential(chain_env, holder, anchor=False)
    r = present(client, holder.present(cred, new_request(client)))
    record(record_property, "T13", "Signed by a trusted issuer but never anchored", "denied, NOT_ANCHORED", f"{r['access']}, {r['reason_code']}")
    assert r["access"] == "denied" and r["reason_code"] == "NOT_ANCHORED"


@pytest.mark.parametrize("variant,body", [
    ("malformed JSON", b'{"type": "StudentPresentation", '),
    ("oversized input", json.dumps({"pad": "A" * 200_000}).encode()),
])
def test_T14_malformed_and_oversized(client, variant, body, record_property):
    resp = client.post("/api/verifier/presentations", data=body, content_type="application/json")
    text = resp.get_data(as_text=True)
    r = resp.get_json()
    leaked = any(s in text for s in ("Traceback", "File \"", "werkzeug", "Exception"))
    record(record_property, "T14", f"{variant.capitalize()}", "denied, MALFORMED, no stack trace",
           f"HTTP {resp.status_code}, {r.get('access')}, {r.get('reason_code') or r.get('error')}, stack trace leaked: {leaked}")
    assert (r.get("reason_code") or r.get("error")) == "MALFORMED"
    assert r.get("access", "denied") == "denied"
    assert not leaked


def test_T15_chain_stopped_during_verification(tmp_path, record_property):
    """Starts a dedicated node, issues a valid credential, STOPS the node, then verifies."""
    port = free_port()
    proc = start_node(port)
    try:
        rpc = f"http://127.0.0.1:{port}"
        w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 5}))
        admin_key, issuer_key = new_key(), new_key()
        for k in (admin_key, issuer_key):
            w3.provider.make_request("hardhat_setBalance", [Account.from_key(k).address, hex(10**21)])
        dep_file = tmp_path / "t15.json"
        dep = deploy_registry(w3, admin_key, dep_file)
        cfg = {
            "RPC_URL": rpc, "CHAIN_ID": "31337", "ADMIN_PRIVATE_KEY": admin_key, "ISSUER_PRIVATE_KEY": issuer_key,
            "ADMIN_API_TOKEN": ADMIN_TOKEN, "ISSUER_API_TOKEN": ISSUER_TOKEN, "DATABASE_PATH": str(tmp_path / "t15.db"),
            "FLASK_SECRET_KEY": "t", "DEPLOYMENT_FILE": str(dep_file), "CHAIN_TIMEOUT_SECONDS": 2, "LOG_FILE": "",
        }
        app = create_app(cfg)
        client = app.test_client()
        reg = client.post("/api/admin/issuers", json={"address": Account.from_key(issuer_key).address, "name": "Demo University"},
                          headers={"X-Admin-Token": ADMIN_TOKEN})
        assert reg.status_code == 200 and dep["address"]
        holder, cred = issued(client)
        req = new_request(client)
        warmup = client.get("/api/health").status_code
    finally:
        stop_node(proc)
    r = present(client, holder.present(cred, req))
    health_after = client.get("/api/health").status_code
    record(record_property, "T15", "Chain stopped during verification", "denied, CHAIN_UNAVAILABLE (fail closed)",
           f"health before {warmup}, after {health_after}; {r['access']}, {r['reason_code']}")
    assert warmup == 200 and health_after == 503
    assert r["access"] == "denied" and r["reason_code"] == "CHAIN_UNAVAILABLE"
