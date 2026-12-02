"""Shared pytest fixtures.

The session starts its OWN Hardhat node on a free port (never the dev chain on 8545),
deploys a fresh IdentityRegistry with freshly generated random keys (funded with the
local-only `hardhat_setBalance` RPC), and builds Flask apps with injected config.
Nothing here reads backend/.env or uses any committed key.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from eth_account import Account
from web3 import Web3

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from backend.app import create_app  # noqa: E402
from backend.app import credentials as vc  # noqa: E402

ARTIFACT = REPO / "artifacts" / "contracts" / "IdentityRegistry.sol" / "IdentityRegistry.json"
ADMIN_TOKEN = "test-admin-token"
ISSUER_TOKEN = "test-issuer-token"
NPX = "npx.cmd" if os.name == "nt" else "npx"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_node(port: int) -> subprocess.Popen:
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    proc = subprocess.Popen(
        [NPX, "hardhat", "node", "--port", str(port)],
        cwd=REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
    )
    w3 = Web3(Web3.HTTPProvider(f"http://127.0.0.1:{port}", request_kwargs={"timeout": 2}))
    deadline = time.time() + 120
    while time.time() < deadline:
        try:
            if w3.eth.chain_id == 31337:
                return proc
        except Exception:
            time.sleep(0.5)
    stop_node(proc)
    raise RuntimeError("Hardhat node did not start")


def stop_node(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()


def new_key() -> str:
    return "0x" + bytes(Account.create().key).hex()


def send_tx(w3: Web3, key: str, tx: dict) -> dict:
    acct = Account.from_key(key)
    tx.setdefault("from", acct.address)
    tx.setdefault("nonce", w3.eth.get_transaction_count(acct.address, "pending"))
    tx.setdefault("chainId", 31337)
    signed = acct.sign_transaction(tx)
    receipt = w3.eth.wait_for_transaction_receipt(w3.eth.send_raw_transaction(signed.raw_transaction))
    assert receipt["status"] == 1
    return receipt


def deploy_registry(w3: Web3, admin_key: str, out_file: Path) -> dict:
    artifact = json.loads(ARTIFACT.read_text(encoding="utf-8"))
    contract = w3.eth.contract(abi=artifact["abi"], bytecode=artifact["bytecode"])
    admin = Account.from_key(admin_key)
    tx = contract.constructor(admin.address).build_transaction({
        "from": admin.address, "nonce": w3.eth.get_transaction_count(admin.address), "chainId": 31337,
    })
    receipt = send_tx(w3, admin_key, tx)
    dep = {"chainId": 31337, "address": receipt["contractAddress"], "owner": admin.address, "blockNumber": receipt["blockNumber"]}
    out_file.write_text(json.dumps(dep), encoding="utf-8")
    return dep


class ChainEnv(SimpleNamespace):
    """A running test node with a deployed registry and funded random keys."""

    def fund(self, *keys: str) -> None:
        for key in keys:
            addr = Account.from_key(key).address
            self.w3.provider.make_request("hardhat_setBalance", [addr, hex(10**21)])

    def registry(self):
        return self.w3.eth.contract(address=self.deployment["address"], abi=self.abi)

    def call(self, key: str, fn_name: str, *args) -> dict:
        fn = getattr(self.registry().functions, fn_name)(*args)
        addr = Account.from_key(key).address
        tx = fn.build_transaction({"from": addr, "nonce": self.w3.eth.get_transaction_count(addr, "pending"), "chainId": 31337})
        return send_tx(self.w3, key, tx)

    def register_issuer(self, issuer_key: str, name: str = "Demo University") -> None:
        self.call(self.admin_key, "registerIssuer", Account.from_key(issuer_key).address, name)

    def config(self, tmp_path: Path, **overrides) -> dict:
        cfg = {
            "RPC_URL": self.rpc_url,
            "CHAIN_ID": "31337",
            "ADMIN_PRIVATE_KEY": self.admin_key,
            "ISSUER_PRIVATE_KEY": self.issuer_key,
            "ADMIN_API_TOKEN": ADMIN_TOKEN,
            "ISSUER_API_TOKEN": ISSUER_TOKEN,
            "DATABASE_PATH": str(tmp_path / "app.db"),
            "FLASK_SECRET_KEY": "test-secret",
            "DEPLOYMENT_FILE": str(self.deployment_file),
            "CHAIN_TIMEOUT_SECONDS": 3,
            "LOG_FILE": "",
        }
        cfg.update(overrides)
        return cfg


def _ensure_compiled() -> None:
    if not ARTIFACT.exists():
        subprocess.run([NPX, "hardhat", "compile"], cwd=REPO, check=True)


@pytest.fixture(scope="session")
def chain_env(tmp_path_factory) -> ChainEnv:
    _ensure_compiled()
    port = free_port()
    proc = start_node(port)
    rpc = f"http://127.0.0.1:{port}"
    w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 10}))
    env = ChainEnv(
        w3=w3, rpc_url=rpc, proc=proc,
        admin_key=new_key(), issuer_key=new_key(), other_issuer_key=new_key(), stranger_key=new_key(),
        abi=json.loads(ARTIFACT.read_text(encoding="utf-8"))["abi"],
    )
    env.fund(env.admin_key, env.issuer_key, env.other_issuer_key, env.stranger_key)
    env.deployment_file = tmp_path_factory.mktemp("deploy") / "localhost.json"
    env.deployment = deploy_registry(w3, env.admin_key, env.deployment_file)
    env.register_issuer(env.issuer_key, "Demo University")
    yield env
    stop_node(proc)


@pytest.fixture
def app(chain_env, tmp_path):
    application = create_app(chain_env.config(tmp_path))
    application.config["TESTING"] = True
    return application


@pytest.fixture
def client(app):
    return app.test_client()


# ----- helpers used by several test files ---------------------------------------

class Holder:
    """Plays the student wallet in tests (same recipe as static/js/wallet.js)."""

    def __init__(self, key: str | None = None):
        self.key = key or new_key()
        self.address = Account.from_key(self.key).address
        self.did = vc.did_for(self.address)

    def present(self, credential: dict, request: dict, *, signing_key: str | None = None, holder_did: str | None = None) -> dict:
        holder_did = holder_did or self.did
        h = credential.get("proof", {}).get("credentialHash") or vc.credential_hash(credential)
        payload = vc.holder_payload(h, holder_did, request["nonce"], request["request_id"])
        payload_hash = vc.holder_payload_hash(payload)
        return {
            "type": "StudentPresentation",
            "holder": holder_did,
            "requestId": request["request_id"],
            "nonce": request["nonce"],
            "verifiableCredential": credential,
            "holderProof": {
                "type": "EthereumEip191Signature",
                "payloadHash": payload_hash,
                "signature": vc.sign_hash(payload_hash, signing_key or self.key),
            },
        }


def issue_via_api(client, holder_did: str, **fields) -> dict:
    body = {
        "holder_did": holder_did,
        "label": "Test cohort",
        "student_id": "DEMO-0001",
        "programme": "BSc Computer Science",
        "enrollment_status": "enrolled",
        "valid_days": 365,
    }
    body.update(fields)
    r = client.post("/api/issuer/credentials", json=body, headers={"X-Issuer-Token": ISSUER_TOKEN})
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def claim_via_api(client, code: str) -> dict:
    r = client.post("/api/wallet/claim", json={"claim_code": code})
    assert r.status_code == 200, r.get_json()
    return r.get_json()["credential"]
