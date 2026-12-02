"""web3.py wrapper around the IdentityRegistry contract.

- Loads the contract address from deployments/localhost.json (re-read when the file
  changes, so a redeploy by dev-up.ps1 is picked up) and the ABI from contract_abi.json.
- Read helpers raise ChainUnavailable on any connection/deployment problem, so callers
  can fail closed.
- Writes go through one lock so two requests never pick the same nonce.
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass

from eth_account import Account
from web3 import Web3
from web3.exceptions import ContractLogicError

STATUS_NAMES = {0: "None", 1: "Active", 2: "Revoked"}
EVENT_NAMES = ("IssuerRegistered", "IssuerDeactivated", "CredentialIssued", "CredentialRevoked")


class ChainUnavailable(Exception):
    """The node cannot be reached, or the contract is not deployed there."""


class ContractRevert(Exception):
    """A transaction or call was rejected by the contract. `error` is the custom error name."""

    def __init__(self, error: str, args: tuple = ()):
        super().__init__(error)
        self.error = error
        self.args_ = args


@dataclass
class CredentialStatus:
    status: str  # "None" | "Active" | "Revoked"
    issuer: str
    issued_at: int
    revoked_at: int


class Chain:
    def __init__(self, rpc_url: str, chain_id: int, deployment_file: str, abi_file: str, timeout: float = 5):
        self.rpc_url = rpc_url
        self.chain_id = chain_id
        self.deployment_file = deployment_file
        with open(abi_file, encoding="utf-8") as f:
            self.abi = json.load(f)
        self.w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": timeout}))
        self._tx_lock = threading.Lock()
        self._deployment_mtime: float | None = None
        self._deployment: dict | None = None
        self._contract = None
        self._error_selectors = self._build_error_selectors()

    # ----- setup -------------------------------------------------------------

    def _build_error_selectors(self) -> dict[str, tuple[str, list[str]]]:
        selectors = {}
        for item in self.abi:
            if item.get("type") == "error":
                types = [i["type"] for i in item.get("inputs", [])]
                sig = f"{item['name']}({','.join(types)})"
                selectors[Web3.to_hex(Web3.keccak(text=sig)[:4])] = (item["name"], types)
        return selectors

    def deployment(self) -> dict:
        try:
            mtime = os.path.getmtime(self.deployment_file)
        except OSError as exc:
            raise ChainUnavailable("contract not deployed (no deployment file)") from exc
        if self._deployment is None or mtime != self._deployment_mtime:
            with open(self.deployment_file, encoding="utf-8") as f:
                self._deployment = json.load(f)
            self._deployment_mtime = mtime
            self._contract = self.w3.eth.contract(
                address=Web3.to_checksum_address(self._deployment["address"]), abi=self.abi
            )
        return self._deployment

    @property
    def contract(self):
        self.deployment()
        return self._contract

    def _read(self, fn):
        """Runs a read-only call; any failure becomes ChainUnavailable (fail closed)."""
        try:
            return fn()
        except ChainUnavailable:
            raise
        except ContractLogicError as exc:
            raise ChainUnavailable(f"unexpected contract error: {type(exc).__name__}") from exc
        except Exception as exc:  # connection refused, timeout, bad response...
            raise ChainUnavailable(type(exc).__name__) from exc

    def health(self) -> dict:
        def check():
            chain_id = self.w3.eth.chain_id
            if chain_id != self.chain_id:
                raise ChainUnavailable(f"wrong chain id {chain_id}")
            dep = self.deployment()
            code = self.w3.eth.get_code(Web3.to_checksum_address(dep["address"]))
            if not code or code == b"":
                raise ChainUnavailable("no contract code at the deployed address (chain restarted?)")
            return {"chain_id": chain_id, "contract": dep["address"], "block": self.w3.eth.block_number}

        return self._read(check)

    # ----- reads ---------------------------------------------------------------

    def is_trusted_issuer(self, address: str) -> bool:
        return bool(self._read(lambda: self.contract.functions.isTrustedIssuer(Web3.to_checksum_address(address)).call()))

    def get_issuer(self, address: str) -> dict:
        registered, active, registered_at = self._read(
            lambda: self.contract.functions.getIssuer(Web3.to_checksum_address(address)).call()
        )
        return {"registered": registered, "active": active, "registered_at": registered_at}

    def get_credential_status(self, credential_hash: str) -> CredentialStatus:
        status, issuer, issued_at, revoked_at = self._read(
            lambda: self.contract.functions.getCredentialStatus(Web3.to_bytes(hexstr=credential_hash)).call()
        )
        return CredentialStatus(STATUS_NAMES.get(status, "None"), issuer, issued_at, revoked_at)

    def events(self) -> list[dict]:
        """All registry events since deployment, oldest first. Hashes and addresses only (plus org names)."""

        def fetch():
            dep = self.deployment()
            start = int(dep.get("blockNumber", 0))
            out = []
            for name in EVENT_NAMES:
                for log in getattr(self.contract.events, name)().get_logs(from_block=start, to_block="latest"):
                    args = dict(log["args"])
                    item = {
                        "event": name,
                        "block": log["blockNumber"],
                        "log_index": log["logIndex"],
                        "tx_hash": Web3.to_hex(log["transactionHash"]),
                        "issuer": args.get("issuer"),
                    }
                    if "credentialHash" in args:
                        item["credential_hash"] = Web3.to_hex(args["credentialHash"])
                    if "name" in args:
                        item["name"] = args["name"]
                    if "revokedBy" in args:
                        item["revoked_by"] = args["revokedBy"]
                    out.append(item)
            out.sort(key=lambda e: (e["block"], e["log_index"]))
            return out

        return self._read(fetch)

    # ----- writes --------------------------------------------------------------

    def _decode_revert(self, exc: ContractLogicError) -> ContractRevert:
        data = exc.data if isinstance(exc.data, str) else None
        if data and data.startswith("0x") and len(data) >= 10:
            sel = data[:10].lower()
            if sel in self._error_selectors:
                name, types = self._error_selectors[sel]
                try:
                    args = tuple(self.w3.codec.decode(types, bytes.fromhex(data[10:])))
                except Exception:
                    args = ()
                return ContractRevert(name, args)
        return ContractRevert("UnknownRevert")

    def send(self, private_key: str, fn_name: str, *args) -> str:
        """Signs and sends a contract transaction; waits for the receipt. Returns the tx hash.

        Raises ContractRevert (with the custom error name) or ChainUnavailable.
        """
        account = Account.from_key(private_key)
        with self._tx_lock:
            try:
                fn = getattr(self.contract.functions, fn_name)(*args)
                nonce = self.w3.eth.get_transaction_count(account.address, "pending")
                tx = fn.build_transaction({"from": account.address, "nonce": nonce, "chainId": self.chain_id})
                signed = account.sign_transaction(tx)
                tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
                receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
            except ChainUnavailable:
                raise
            except ContractLogicError as exc:
                raise self._decode_revert(exc) from exc
            except Exception as exc:
                raise ChainUnavailable(type(exc).__name__) from exc
            if receipt["status"] != 1:
                raise ContractRevert("TransactionFailed")
            return Web3.to_hex(tx_hash)
