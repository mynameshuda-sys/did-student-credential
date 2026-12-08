"""Backend tests. Each run starts its own Hardhat node on a free port with fresh random keys.
Run from the project root:  python -m pytest backend -q   (after `npx hardhat compile`)"""
import copy, json, os, socket, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from eth_account import Account
from web3 import Web3

sys.path.insert(0, str(Path(__file__).parent))
import app as backend  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "artifacts" / "contracts" / "IdentityRegistry.sol" / "IdentityRegistry.json"
TOKENS = {"ADMIN_API_TOKEN": "admin-test", "ISSUER_API_TOKEN": "issuer-test"}
key = lambda: "0x" + bytes(Account.create().key).hex()  # noqa: E731


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def send(w3, k, fn):
    acct = Account.from_key(k)
    tx = fn.build_transaction({"from": acct.address, "chainId": 31337, "nonce": w3.eth.get_transaction_count(acct.address)})
    return w3.eth.wait_for_transaction_receipt(w3.eth.send_raw_transaction(acct.sign_transaction(tx).raw_transaction))


@pytest.fixture(scope="session")
def chain(tmp_path_factory):
    port = free_port()
    node = subprocess.Popen(["npx.cmd" if os.name == "nt" else "npx", "hardhat", "node", "--port", str(port)],
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    w3 = Web3(Web3.HTTPProvider(f"http://127.0.0.1:{port}"))
    for _ in range(120):
        try:
            w3.eth.chain_id
            break
        except Exception:
            time.sleep(1)
    admin, issuer = key(), key()
    for k in (admin, issuer):
        w3.provider.make_request("hardhat_setBalance", [Account.from_key(k).address, hex(10**21)])
    art = json.loads(ARTIFACT.read_text())
    rc = send(w3, admin, w3.eth.contract(abi=art["abi"], bytecode=art["bytecode"]).constructor(Account.from_key(admin).address))
    registry = w3.eth.contract(address=rc["contractAddress"], abi=art["abi"])
    send(w3, admin, registry.functions.registerIssuer(Account.from_key(issuer).address, "Demo University"))
    tmp = tmp_path_factory.mktemp("chain")
    (tmp / "dep.json").write_text(json.dumps({"address": rc["contractAddress"], "blockNumber": rc["blockNumber"]}))
    (tmp / "abi.json").write_text(json.dumps(art["abi"]))
    cfg = {"RPC_URL": f"http://127.0.0.1:{port}", "ADMIN_PRIVATE_KEY": admin, "ISSUER_PRIVATE_KEY": issuer,
           "DEPLOYMENT_FILE": str(tmp / "dep.json"), "ABI_FILE": str(tmp / "abi.json"), **TOKENS}
    yield {"w3": w3, "registry": registry, "admin": admin, "issuer": issuer, "cfg": cfg}
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(node.pid), "/T", "/F"], capture_output=True)
    else:
        node.terminate()


@pytest.fixture
def client(chain, tmp_path):
    return backend.create_app({**chain["cfg"], "DATABASE_PATH": str(tmp_path / "app.db")}).test_client()


class Holder:
    def __init__(self):
        self.key = key()
        self.did = backend.did_for(Account.from_key(self.key).address)

    def present(self, cred, req, signing_key=None, did=None):
        did, h = did or self.did, cred["proof"]["credentialHash"]
        sig = backend.sign(backend.keccak_json(backend.holder_payload(h, did, req["nonce"], req["request_id"])), signing_key or self.key)
        return {"type": "StudentPresentation", "holder": did, "requestId": req["request_id"], "nonce": req["nonce"],
                "verifiableCredential": cred, "holderProof": {"type": "EthereumEip191Signature", "signature": sig}}


def issue(client, holder):
    r = client.post("/api/issuer/credentials", headers={"X-Issuer-Token": "issuer-test"}, json={
        "holder_did": holder.did, "label": "Test", "student_id": "DEMO-0001", "programme": "BSc", "enrollment_status": "enrolled"})
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def issued(client):
    holder = Holder()
    return holder, client.post("/api/wallet/claim", json={"claim_code": issue(client, holder)["claim_code"]}).get_json()["credential"]


def request_for(client, claims=("enrollmentStatus", "institution")):
    return client.post("/api/verifier/requests", json={"verifier_name": "Demo Library", "requested_claims": list(claims)}).get_json()


def present(client, body):
    data = body if isinstance(body, (bytes, str)) else json.dumps(body)
    return client.post("/api/verifier/presentations", data=data, content_type="application/json").get_json()


# ---- credentials and API
def test_hash_is_canonical_and_signature_recovers_issuer():
    k = key()
    cred = backend.make_credential(k, Holder().did, "DEMO-1", "Demo University", "BSc", "enrolled", 365)
    shuffled = json.loads(json.dumps(cred, sort_keys=True))
    assert backend.credential_hash(shuffled) == cred["proof"]["credentialHash"]
    assert backend.signer_of(cred["proof"]["credentialHash"], cred["proof"]["proofValue"]) == Account.from_key(k).address
    tampered = copy.deepcopy(cred)
    tampered["credentialSubject"]["enrollmentStatus"] = "graduated"
    assert backend.credential_hash(tampered) != cred["proof"]["credentialHash"]


def test_tokens_required_and_claim_code_works_once(client):
    assert client.post("/api/issuer/credentials", json={}).status_code == 401
    assert client.post("/api/admin/issuers", json={}, headers={"X-Admin-Token": "wrong"}).status_code == 401
    code = issue(client, Holder())["claim_code"]
    assert client.post("/api/wallet/claim", json={"claim_code": code}).status_code == 200
    assert client.post("/api/wallet/claim", json={"claim_code": code}).status_code == 404


def test_security_headers(client):
    assert "script-src 'self'" in client.get("/").headers["Content-Security-Policy"]


# ---- verification matrix
def test_T1_valid_presentation_granted_with_only_requested_claims(client):
    holder, cred = issued(client)
    r = present(client, holder.present(cred, request_for(client)))
    assert r["access"] == "granted" and r["disclosed"] == {"enrollmentStatus": "enrolled", "institution": "Demo University"}


def test_T2_modified_credential(client):
    holder, cred = issued(client)
    cred["credentialSubject"]["enrollmentStatus"] = "graduated"
    assert present(client, holder.present(cred, request_for(client)))["reason_code"] == "BAD_SIGNATURE"


def test_T3_unregistered_issuer_and_T13_not_anchored(client, chain):
    holder = Holder()
    rogue = backend.make_credential(key(), holder.did, "DEMO-1", "Demo University", "BSc", "enrolled", 365)
    assert present(client, holder.present(rogue, request_for(client)))["reason_code"] == "UNTRUSTED_ISSUER"
    unanchored = backend.make_credential(chain["issuer"], holder.did, "DEMO-1", "Demo University", "BSc", "enrolled", 365)
    assert present(client, holder.present(unanchored, request_for(client)))["reason_code"] == "NOT_ANCHORED"


def test_T4_revoked(client):
    holder, cred = issued(client)
    r = client.post(f"/api/issuer/credentials/{cred['proof']['credentialHash']}/revoke", headers={"X-Issuer-Token": "issuer-test"})
    assert r.status_code == 200
    assert present(client, holder.present(cred, request_for(client)))["reason_code"] == "REVOKED"


def test_T5_T6_unauthorized_contract_calls_revert(chain):
    stranger = Account.create().address
    with pytest.raises(Exception, match="0x"):  # custom error data in the revert
        chain["registry"].functions.registerIssuer(stranger, "Fake").call({"from": stranger})
    with pytest.raises(Exception):
        chain["registry"].functions.revokeCredential(b"\x01" * 32).call({"from": stranger})


def test_T7_missing_credential_and_T14_malformed(client):
    holder = Holder()
    req = request_for(client)
    assert present(client, {"type": "StudentPresentation", "holder": holder.did, "requestId": req["request_id"],
                            "nonce": req["nonce"]})["reason_code"] == "MISSING_CREDENTIAL"
    r = present(client, b"{not json")
    assert r["reason_code"] == "MALFORMED" and r["access"] == "denied"


def test_T9_expired(client, chain):
    holder = Holder()
    old = datetime.now(timezone.utc) - timedelta(days=400)
    cred = backend.make_credential(chain["issuer"], holder.did, "DEMO-1", "Demo University", "BSc", "enrolled", 30, start=old)
    assert present(client, holder.present(cred, request_for(client)))["reason_code"] == "EXPIRED"


def test_T11_replay_and_T12_wrong_holder(client):
    holder, cred = issued(client)
    pres = holder.present(cred, request_for(client))
    assert present(client, pres)["access"] == "granted"
    assert present(client, pres)["reason_code"] == "REQUEST_REPLAYED"
    assert present(client, holder.present(cred, request_for(client), signing_key=key()))["reason_code"] == "HOLDER_MISMATCH"


def test_T15_chain_down_fails_closed(chain, tmp_path):
    app = backend.create_app({**chain["cfg"], "RPC_URL": f"http://127.0.0.1:{free_port()}", "DATABASE_PATH": str(tmp_path / "x.db")})
    c = app.test_client()
    holder = Holder()
    cred = backend.make_credential(chain["issuer"], holder.did, "DEMO-1", "Demo University", "BSc", "enrolled", 365)
    r = present(c, holder.present(cred, request_for(c)))
    assert r["access"] == "denied" and r["reason_code"] == "CHAIN_UNAVAILABLE"


def test_credential_only_check_and_audit_has_no_personal_data(client):
    holder, cred = issued(client)
    r = client.post("/api/verifier/check-credential", json=cred).get_json()
    assert r["credential_valid"] is True and "access" not in r
    present(client, holder.present(cred, request_for(client)))
    with client.application.app_context():
        rows = json.dumps([dict(x) for x in backend.db().execute("SELECT * FROM audit").fetchall()])
    assert "DEMO-0001" not in rows and holder.did not in rows and cred["proof"]["credentialHash"] not in rows
