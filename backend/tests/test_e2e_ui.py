"""End-to-end browser test of the full demo flow.

pytest provides a fresh test chain (new contract, fresh random keys, issuer NOT yet
registered) and a real Flask HTTP server on a free port. The browser part is driven by
backend/tests/e2e_flow.mjs with Playwright (npm `playwright-core`) using the installed
Google Chrome, so no browser download is needed.

Screenshots: docs/evidence/ui/   Video: docs/evidence/demo-video/
Run only this test:  python -m pytest backend/tests/test_e2e_ui.py -v
Skip it:             python -m pytest backend/tests -m "not e2e"
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading

import pytest
from eth_account import Account

from backend.app import create_app

from .conftest import ADMIN_TOKEN, ISSUER_TOKEN, REPO, deploy_registry, free_port, new_key

pytestmark = pytest.mark.e2e

SCRIPT = REPO / "backend" / "tests" / "e2e_flow.mjs"
SHOTS = REPO / "docs" / "evidence" / "ui"
VIDEO_DIR = REPO / "docs" / "evidence" / "demo-video"


def _playwright_available() -> bool:
    return (REPO / "node_modules" / "playwright-core").exists() and shutil.which("node") is not None


@pytest.fixture
def live_server(chain_env, tmp_path):
    from werkzeug.serving import make_server

    admin_key, issuer_key = new_key(), new_key()
    chain_env.fund(admin_key, issuer_key)
    dep_file = tmp_path / "e2e-deployment.json"
    deploy_registry(chain_env.w3, admin_key, dep_file)
    app = create_app(chain_env.config(
        tmp_path, ADMIN_PRIVATE_KEY=admin_key, ISSUER_PRIVATE_KEY=issuer_key, DEPLOYMENT_FILE=str(dep_file),
    ))
    port = free_port()
    server = make_server("127.0.0.1", port, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield {"url": f"http://127.0.0.1:{port}", "issuer_address": Account.from_key(issuer_key).address}
    server.shutdown()


@pytest.mark.skipif(not _playwright_available(), reason="npm playwright-core not installed (npm install)")
def test_full_demo_flow_in_browser(live_server, record_property):
    cfg = {
        "base": live_server["url"],
        "adminToken": ADMIN_TOKEN,
        "issuerToken": ISSUER_TOKEN,
        "issuerAddress": live_server["issuer_address"],
        "shotsDir": str(SHOTS),
        "videoDir": str(VIDEO_DIR),
        "slowMo": int(os.environ.get("E2E_SLOWMO", "120")),
    }
    node = "node.exe" if os.name == "nt" else "node"
    proc = subprocess.run([node, str(SCRIPT), json.dumps(cfg)], cwd=REPO, capture_output=True, text=True, timeout=300)
    lines = [ln for ln in proc.stdout.strip().splitlines() if ln.startswith("{")]
    assert lines, f"no result from e2e_flow.mjs; stderr: {proc.stderr[-2000:]}"
    result = json.loads(lines[-1])
    for s in result["steps"]:
        print(f"  ok  {s['name']} ({s['ms']} ms)")
    record_property("browser_steps", str(len(result["steps"])))
    assert result["ok"], f"{result.get('error')}; console errors: {result.get('consoleErrors')}; steps done: {[s['name'] for s in result['steps']]}"
    assert proc.returncode == 0
    assert len(result["steps"]) == 10
    assert result["consoleErrors"] == []
