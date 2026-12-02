"""Secret scan for the security checklist (docs/security-and-limitations.md).

Checks, printing PASS/FAIL per item and never printing a secret:
  1. backend/.env and .env were never committed (whole git history).
  2. No 64-hex string anywhere in git history (all commits, all files) is the private key of
     a local test account (addresses from the running node's eth_accounts) or of the
     configured admin/issuer (addresses derived from backend/.env inside this process).
     Note: credential hashes and tx hashes are also 64-hex, so a plain grep cannot tell
     them apart; deriving the address and comparing is the reliable test.
  3. No such key in backend/app/static or backend/app/templates (working tree).
  4. No API token value from backend/.env appears in git history.

Usage: .venv\\Scripts\\python.exe scripts\\secret_scan.py
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import requests
from dotenv import dotenv_values
from eth_account import Account

REPO = Path(__file__).resolve().parent.parent
HEX64 = re.compile(r"(?<![0-9a-fA-F])(?:0x)?([0-9a-fA-F]{64})(?![0-9a-fA-F])")
failures = 0


def result(name: str, ok: bool, detail: str) -> None:
    global failures
    print(f"{'PASS' if ok else 'FAIL'}  {name:<58} {detail}")
    failures += 0 if ok else 1


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


# Known addresses whose keys must never appear
env = dotenv_values(REPO / "backend" / ".env") if (REPO / "backend" / ".env").exists() else {}
protected: set[str] = set()
for key_name in ("ADMIN_PRIVATE_KEY", "ISSUER_PRIVATE_KEY"):
    if env.get(key_name):
        protected.add(Account.from_key(env[key_name]).address.lower())
try:
    r = requests.post(env.get("RPC_URL") or "http://127.0.0.1:8545", json={"jsonrpc": "2.0", "id": 1, "method": "eth_accounts", "params": []}, timeout=3)
    protected |= {a.lower() for a in r.json()["result"]}
    node_note = "local node accounts included"
except Exception:
    node_note = "local node not running; only .env addresses checked"
print(f"Protected addresses: {len(protected)} ({node_note})\n")

# 1. .env never committed
env_history = git("log", "--all", "--oneline", "--", "backend/.env", ".env")
result("backend/.env and .env never committed", env_history.strip() == "", "git log --all -- backend/.env .env is empty" if not env_history.strip() else "FOUND in history")

# 2. history scan
history = git("log", "--all", "-p", "--no-color", "--text")
candidates = {m.group(1).lower() for m in HEX64.finditer(history)}
leaks = 0
for c in candidates:
    try:
        if Account.from_key("0x" + c).address.lower() in protected:
            leaks += 1
    except Exception:
        continue
result("No protected private key in git history", leaks == 0, f"{len(candidates)} distinct 64-hex strings checked, {leaks} are protected keys")

# 3. static + templates
front_leaks = 0
front_files = 0
for folder in ("backend/app/static", "backend/app/templates"):
    for f in (REPO / folder).rglob("*"):
        if f.is_file() and f.suffix in {".js", ".html", ".css", ".json", ".md"}:
            front_files += 1
            for m in HEX64.finditer(f.read_text(encoding="utf-8", errors="replace")):
                try:
                    if Account.from_key("0x" + m.group(1)).address.lower() in protected:
                        front_leaks += 1
                except Exception:
                    pass
result("No protected private key in static/ or templates/", front_leaks == 0, f"{front_files} files checked")

# 4. API tokens / Flask secret not in history
token_hits = [k for k in ("ADMIN_API_TOKEN", "ISSUER_API_TOKEN", "FLASK_SECRET_KEY") if env.get(k) and env[k] in history]
result("API tokens and Flask secret not in git history", not token_hits, "checked" if env else "no backend/.env to compare")

print("\nSECRET SCAN PASSED" if failures == 0 else "\nSECRET SCAN FAILED")
sys.exit(1 if failures else 0)
