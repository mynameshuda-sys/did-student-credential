"""Runs the full demo in a real browser against the RUNNING dev stack (started by dev-up.ps1).

It drives Google Chrome with Playwright through: admin -> wallet DID -> issue -> claim ->
present (granted) -> revoke -> present (denied: REVOKED) -> tampered (BAD_SIGNATURE) -> activity.
Screenshots and a video go to docs/evidence/live-demo/.

Tokens are read from backend/.env inside this process and passed only to the local browser
script; nothing secret is printed.

Usage:  .\\.venv\\Scripts\\python.exe scripts\\run_demo.py [--slow-mo 500]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import requests
from dotenv import dotenv_values

REPO = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slow-mo", type=int, default=500, help="milliseconds between browser actions (for a watchable video)")
    ap.add_argument("--base", default="http://127.0.0.1:5000", help="app URL, e.g. your public demo link")
    ap.add_argument("--out", default="docs/evidence/live-demo", help="folder for screenshots and video")
    args = ap.parse_args()
    BASE = args.base.rstrip("/")

    try:
        health = requests.get(BASE + "/api/health", timeout=5).json()
    except Exception:
        print("The app is not running at http://127.0.0.1:5000. Start it with .\\scripts\\dev-up.ps1")
        return 1
    if not health.get("ok"):
        print("The app is up but the chain is not:", health.get("message"))
        return 1

    public = bool(health.get("public_demo"))
    env = {} if public else dotenv_values(REPO / "backend" / ".env")
    out_dir = REPO / args.out
    cfg = {
        "base": BASE,
        "adminToken": env.get("ADMIN_API_TOKEN", ""),
        "issuerToken": env.get("ISSUER_API_TOKEN", ""),
        "issuerAddress": health["issuer_address"],
        "shotsDir": str(out_dir),
        "videoDir": str(out_dir / "video"),
        "slowMo": args.slow_mo,
        "seeded": True,
        "publicDemo": public,
    }
    print(f"Demo against {BASE} ({'PUBLIC DEMO mode' if public else 'local mode'}, chain {health['chain_id']}, contract {health['contract']}, block {health['block']})")
    proc = subprocess.run(["node", str(REPO / "backend" / "tests" / "e2e_flow.mjs"), json.dumps(cfg)],
                          cwd=REPO, capture_output=True, text=True, timeout=600, shell=sys.platform == "win32")
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    if not lines:
        print("No result from the browser script.", proc.stderr[-1500:])
        return 1
    result = json.loads(lines[-1])
    for s in result["steps"]:
        print(f"  ok  {s['name']}  ({s['ms']} ms)")
    if result["ok"]:
        print(f"\nDEMO PASSED: {len(result['steps'])} steps. Screenshots and video in {args.out}/")
        return 0
    print("\nDEMO FAILED:", result.get("error"))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
