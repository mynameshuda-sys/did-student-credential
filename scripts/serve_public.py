"""Entry point for the hosted PUBLIC DEMO (used by the Dockerfile; also runnable locally).

What it does, in order:
  1. Starts a PRIVATE Hardhat chain inside this machine/container on 127.0.0.1 (never exposed).
  2. Generates fresh random admin and issuer keys in memory, funds them on that private chain
     (hardhat_setBalance), deploys IdentityRegistry and registers "Demo University".
     No key is written to git, to a file in the repo, or to the logs.
  3. Serves the Flask app with waitress on HOST:PORT (Render expects 0.0.0.0:$PORT, default 10000)
     in PUBLIC_DEMO mode: no tokens for issuing, admin writes disabled, per-browser isolation,
     rate limits, public-demo banner.
  4. Exits if the chain process dies, so the host restarts the whole demo cleanly.

Everything is in memory or in backend/instance/, so each restart is a fresh, empty demo.

Run locally:  .\\.venv\\Scripts\\python.exe scripts\\serve_public.py   (then open http://127.0.0.1:10000)
Environment:  PORT (default 10000), HOST (default 0.0.0.0), CHAIN_PORT (default 8545)
"""
from __future__ import annotations

import atexit
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from eth_account import Account
from web3 import Web3

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

ARTIFACT = REPO / "artifacts" / "contracts" / "IdentityRegistry.sol" / "IdentityRegistry.json"
INSTANCE = REPO / "backend" / "instance"
PORT = int(os.environ.get("PORT", "10000"))
HOST = os.environ.get("HOST", "0.0.0.0")
CHAIN_PORT = int(os.environ.get("CHAIN_PORT", "8545"))
RPC = f"http://127.0.0.1:{CHAIN_PORT}"


def log(msg: str) -> None:
    print(f"[serve_public] {msg}", flush=True)


def npx() -> str:
    return shutil.which("npx.cmd" if os.name == "nt" else "npx") or "npx"


def start_chain() -> subprocess.Popen:
    if not ARTIFACT.exists():
        log("compiling contract")
        subprocess.run([npx(), "hardhat", "compile"], cwd=REPO, check=True)
    log(f"starting private chain on 127.0.0.1:{CHAIN_PORT}")
    proc = subprocess.Popen(
        [npx(), "hardhat", "node", "--hostname", "127.0.0.1", "--port", str(CHAIN_PORT)],
        cwd=REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    atexit.register(lambda: proc.poll() is None and proc.kill())
    w3 = Web3(Web3.HTTPProvider(RPC, request_kwargs={"timeout": 3}))
    deadline = time.time() + 180
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit("[serve_public] the chain process exited during start-up")
        try:
            if w3.eth.chain_id == 31337:
                return proc
        except Exception:
            time.sleep(1)
    raise SystemExit("[serve_public] the chain did not start within 180 s")


def send(w3: Web3, key: str, tx: dict) -> dict:
    acct = Account.from_key(key)
    tx.setdefault("from", acct.address)
    tx.setdefault("nonce", w3.eth.get_transaction_count(acct.address, "pending"))
    tx.setdefault("chainId", 31337)
    signed = acct.sign_transaction(tx)
    receipt = w3.eth.wait_for_transaction_receipt(w3.eth.send_raw_transaction(signed.raw_transaction), timeout=60)
    if receipt["status"] != 1:
        raise SystemExit("[serve_public] set-up transaction failed")
    return receipt


def set_up_chain() -> dict:
    w3 = Web3(Web3.HTTPProvider(RPC, request_kwargs={"timeout": 30}))
    admin_key = "0x" + secrets.token_hex(32)
    issuer_key = "0x" + secrets.token_hex(32)
    admin, issuer = Account.from_key(admin_key), Account.from_key(issuer_key)
    for addr in (admin.address, issuer.address):
        w3.provider.make_request("hardhat_setBalance", [addr, hex(10**21)])  # local-only RPC method

    artifact = json.loads(ARTIFACT.read_text(encoding="utf-8"))
    factory = w3.eth.contract(abi=artifact["abi"], bytecode=artifact["bytecode"])
    receipt = send(w3, admin_key, factory.constructor(admin.address).build_transaction({
        "from": admin.address, "nonce": w3.eth.get_transaction_count(admin.address), "chainId": 31337,
    }))
    address = receipt["contractAddress"]
    registry = w3.eth.contract(address=address, abi=artifact["abi"])
    send(w3, admin_key, registry.functions.registerIssuer(issuer.address, "Demo University").build_transaction({
        "from": admin.address, "nonce": w3.eth.get_transaction_count(admin.address, "pending"), "chainId": 31337,
    }))
    log(f"contract {address}; Demo University {issuer.address} registered (keys kept in memory only)")

    INSTANCE.mkdir(parents=True, exist_ok=True)
    dep_file = INSTANCE / "public-deployment.json"
    dep_file.write_text(json.dumps({
        "network": "private-demo", "chainId": 31337, "address": address,
        "owner": admin.address, "blockNumber": receipt["blockNumber"],
    }), encoding="utf-8")
    return {"admin_key": admin_key, "issuer_key": issuer_key, "deployment_file": str(dep_file)}


def watch_chain(proc: subprocess.Popen) -> None:
    def loop():
        while proc.poll() is None:
            time.sleep(5)
        log("the private chain stopped; exiting so the host restarts the demo")
        os._exit(1)

    threading.Thread(target=loop, daemon=True).start()


def main() -> None:
    proc = start_chain()
    keys = set_up_chain()

    db_path = INSTANCE / "public-demo.db"
    if db_path.exists():
        db_path.unlink()  # a fresh chain means a fresh app database

    from waitress import serve

    from backend.app import create_app

    app = create_app({
        "RPC_URL": RPC,
        "CHAIN_ID": "31337",
        "ADMIN_PRIVATE_KEY": keys["admin_key"],
        "ISSUER_PRIVATE_KEY": keys["issuer_key"],
        # Tokens are not used in public demo mode; random values keep the config complete.
        "ADMIN_API_TOKEN": secrets.token_hex(24),
        "ISSUER_API_TOKEN": secrets.token_hex(24),
        "DATABASE_PATH": str(db_path),
        "FLASK_SECRET_KEY": secrets.token_hex(32),
        "DEPLOYMENT_FILE": keys["deployment_file"],
        "LOG_FILE": str(INSTANCE / "public-demo.log"),
        "PUBLIC_DEMO": True,
    })
    watch_chain(proc)
    log(f"serving the public demo on http://{HOST}:{PORT}")
    serve(app, host=HOST, port=PORT, threads=8, ident="demo")


if __name__ == "__main__":
    main()
