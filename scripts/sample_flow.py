"""Captures a REAL sample transaction flow from the running dev stack and writes
docs/sample-transaction-flow.md (inputs, outputs, on-chain receipts and events).

Needs: .\\scripts\\dev-up.ps1 running (app on 127.0.0.1:5000, chain on 127.0.0.1:8545).
The API tokens are read from backend/.env inside this process and never written out.

Usage: .\\.venv\\Scripts\\python.exe scripts\\sample_flow.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import dotenv_values
from eth_account import Account
from web3 import Web3
from web3.exceptions import ContractLogicError
from web3.logs import EventLogErrorFlags

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from backend.app import credentials as vc  # noqa: E402

BASE = "http://127.0.0.1:5000"
OUT = REPO / "docs" / "sample-transaction-flow.md"
STATUS = {0: "None", 1: "Active", 2: "Revoked"}

env = dotenv_values(REPO / "backend" / ".env")
w3 = Web3(Web3.HTTPProvider(env.get("RPC_URL") or "http://127.0.0.1:8545"))
dep = json.loads((REPO / "deployments" / "localhost.json").read_text(encoding="utf-8"))
abi = json.loads((REPO / "backend" / "app" / "contract_abi.json").read_text(encoding="utf-8"))
registry = w3.eth.contract(address=dep["address"], abi=abi)
md: list[str] = []


def block(lang: str, obj) -> None:
    text = obj if isinstance(obj, str) else json.dumps(obj, indent=2)
    md.append(f"```{lang}\n{text}\n```\n")


def api(method: str, path: str, body=None, headers=None) -> dict:
    r = requests.request(method, BASE + path, json=body, headers=headers or {}, timeout=30)
    return {"status": r.status_code, "body": r.json()}


def receipt_summary(tx_hash: str) -> dict:
    tx = w3.eth.get_transaction(tx_hash)
    rc = w3.eth.get_transaction_receipt(tx_hash)
    fn, args = registry.decode_function_input(tx["input"])
    events = []
    for name in ("CredentialIssued", "CredentialRevoked", "IssuerRegistered"):
        for ev in getattr(registry.events, name)().process_receipt(rc, errors=EventLogErrorFlags.Discard):
            events.append({"event": name, "args": {k: (Web3.to_hex(v) if isinstance(v, bytes) else v) for k, v in ev["args"].items()}})
    return {
        "tx_hash": tx_hash,
        "block_number": rc["blockNumber"],
        "status": "success" if rc["status"] == 1 else "reverted",
        "from (signer)": tx["from"],
        "to (contract)": tx["to"],
        "nonce": tx["nonce"],
        "gas_used": rc["gasUsed"],
        "decoded_input": {"function": fn.fn_name, "args": {k: (Web3.to_hex(v) if isinstance(v, bytes) else v) for k, v in args.items()}},
        "raw_input_length_bytes": len(bytes(tx["input"])),
        "events": events,
    }


def chain_status(h: str) -> dict:
    s, issuer, issued_at, revoked_at = registry.functions.getCredentialStatus(bytes.fromhex(h[2:])).call()
    return {"status": STATUS[s], "issuer": issuer, "issuedAt": issued_at, "revokedAt": revoked_at}


def present(cred: dict, holder_key: str, req: dict) -> dict:
    did = vc.did_for(Account.from_key(holder_key).address)
    payload = vc.holder_payload(cred["proof"]["credentialHash"], did, req["nonce"], req["request_id"])
    ph = vc.holder_payload_hash(payload)
    pres = {
        "type": "StudentPresentation", "holder": did, "requestId": req["request_id"], "nonce": req["nonce"],
        "verifiableCredential": cred,
        "holderProof": {"type": "EthereumEip191Signature", "payloadHash": ph, "signature": vc.sign_hash(ph, holder_key)},
    }
    return {"payload": payload, "payload_hash": ph, "presentation": pres}


def main() -> None:
    health = requests.get(BASE + "/api/health", timeout=5).json()
    if not health.get("ok"):
        sys.exit("Start the app first: .\\scripts\\dev-up.ps1")
    issuer_h = {"X-Issuer-Token": env["ISSUER_API_TOKEN"]}
    holder_key = "0x" + bytes(Account.create().key).hex()  # the student's wallet key (random, local)
    holder_did = vc.did_for(Account.from_key(holder_key).address)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    md.append("# Sample transaction flow (real run)\n")
    md.append(f"Captured by `scripts/sample_flow.py` on **{now}** from the running prototype "
              f"(chain ID {health['chain_id']}, contract `{health['contract']}`). Every value below is real output from that run; "
              "all personal data is synthetic. API tokens are not shown. Re-run the script to regenerate this file.\n")
    md.append("Participants in this run: **Demo University** (issuer, "
              f"`{health['issuer_address']}`), a **student wallet** (`{holder_did}`), **Demo Library** (verifier, no key), "
              f"and the **admin** / contract owner (`{health['admin_address']}`).\n")

    # 1. Issue
    md.append("## 1. Issuer signs a credential and anchors its hash on-chain\n")
    body = {"holder_did": holder_did, "label": "Sample flow", "student_id": "DEMO-0042",
            "programme": "BSc Computer Science", "enrollment_status": "enrolled", "valid_days": 365}
    md.append("**Input:** `POST /api/issuer/credentials` (header `X-Issuer-Token: <hidden>`)\n")
    block("json", body)
    r = api("POST", "/api/issuer/credentials", body, issuer_h)
    md.append(f"**Output:** HTTP {r['status']}\n")
    block("json", r["body"])
    issued = r["body"]
    md.append("**The blockchain transaction** (receipt read back from the node). Only the 32-byte hash is in the input; no student data:\n")
    block("json", receipt_summary(issued["tx_hash"]))
    md.append("**On-chain status after issuing:** `getCredentialStatus(hash)`\n")
    block("json", chain_status(issued["credential_hash"]))

    # 2. Claim
    md.append("## 2. The wallet claims the credential with the one-time code\n")
    md.append("**Input:** `POST /api/wallet/claim`\n")
    block("json", {"claim_code": issued["claim_code"]})
    r = api("POST", "/api/wallet/claim", {"claim_code": issued["claim_code"]})
    cred = r["body"]["credential"]
    md.append(f"**Output:** HTTP {r['status']}: the signed credential (kept only in the wallet from now on)\n")
    block("json", r["body"])
    again = api("POST", "/api/wallet/claim", {"claim_code": issued["claim_code"]})
    md.append(f"Using the same code a second time: HTTP {again['status']}\n")
    block("json", again["body"])
    md.append("Recomputing the hash and recovering the signer locally (what every verifier does):\n")
    block("json", {
        "recomputed_hash": vc.credential_hash(cred),
        "matches_proof_hash": vc.credential_hash(cred) == cred["proof"]["credentialHash"],
        "recovered_signer": vc.recover_signer(vc.credential_hash(cred), cred["proof"]["proofValue"]),
        "issuer_in_credential": vc.address_from_did(cred["issuer"]),
    })

    # 3. Request
    md.append("## 3. The verifier creates a request with a one-time nonce\n")
    req_body = {"verifier_name": "Demo Library", "requested_claims": ["enrollmentStatus", "institution"]}
    md.append("**Input:** `POST /api/verifier/requests`\n")
    block("json", req_body)
    req = api("POST", "/api/verifier/requests", req_body)["body"]
    md.append("**Output:**\n")
    block("json", req)

    # 4. Present -> granted
    md.append("## 4. The student consents; the wallet signs and presents\n")
    p = present(cred, holder_key, req)
    md.append("The wallet signs this payload (its keccak-256 hash, EIP-191) with the student's key:\n")
    block("json", {"payload": p["payload"], "payload_hash": p["payload_hash"]})
    shown = dict(p["presentation"])
    shown["verifiableCredential"] = "…the credential from step 2…"
    md.append("**Input:** `POST /api/verifier/presentations`\n")
    block("json", shown)
    res = api("POST", "/api/verifier/presentations", p["presentation"])["body"]
    md.append("**Output (access decision):**\n")
    block("json", res)

    # 5. Replay
    md.append("## 5. Replaying the same presentation\n")
    res = api("POST", "/api/verifier/presentations", p["presentation"])["body"]
    block("json", {k: res[k] for k in ("access", "reason_code", "message")})

    # 6. Unauthorized revoke attempt (validated and rejected by the contract)
    md.append("## 6. An unauthorized account tries to revoke (rejected by the smart contract)\n")
    stranger = Account.create().address
    try:
        registry.functions.revokeCredential(bytes.fromhex(issued["credential_hash"][2:])).call({"from": stranger})
        outcome = {"result": "UNEXPECTED: call succeeded"}
    except ContractLogicError as exc:
        data = exc.data if isinstance(exc.data, str) else ""
        name = "unknown"
        for item in abi:
            if item.get("type") == "error":
                sig = f"{item['name']}({','.join(i['type'] for i in item['inputs'])})"
                if data.lower().startswith(Web3.to_hex(Web3.keccak(text=sig)[:4])):
                    name = item["name"]
        outcome = {"caller": stranger, "result": "reverted", "custom_error": name, "status_unchanged": chain_status(issued["credential_hash"])["status"]}
    block("json", outcome)

    # 7. Revoke by the issuer
    md.append("## 7. The issuer revokes the credential\n")
    r = api("POST", f"/api/issuer/credentials/{issued['credential_hash']}/revoke", None, issuer_h)
    md.append(f"**Input:** `POST /api/issuer/credentials/{issued['credential_hash']}/revoke`  **Output:** HTTP {r['status']}\n")
    block("json", r["body"])
    block("json", receipt_summary(r["body"]["tx_hash"]))
    md.append("**On-chain status after revoking:**\n")
    block("json", chain_status(issued["credential_hash"]))

    # 8. Present again -> denied
    md.append("## 8. Presenting again after revocation\n")
    req2 = api("POST", "/api/verifier/requests", req_body)["body"]
    res = api("POST", "/api/verifier/presentations", present(cred, holder_key, req2)["presentation"])["body"]
    block("json", res)

    md.append("## What this run shows\n")
    md.append("- Each state-changing step (issue, revoke) is one signed transaction, mined straight away into its own block "
              "(Hardhat's default *automine* mode); reads (`getCredentialStatus`) need no transaction.\n"
              "- The transaction input carries only a function selector and a 32-byte hash. The student ID, programme and DID never reach the chain.\n"
              "- The contract itself enforces permissions: the stranger's revoke was rejected with a custom error and the status did not change.\n"
              "- The verifier returned only the two requested claims, rejected the replay, and denied access after revocation.\n")
    OUT.write_text("\n".join(md), encoding="utf-8")
    print(f"Wrote {OUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()
