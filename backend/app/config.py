"""Configuration, read from environment variables (and backend/.env if present).

Process environment variables win over backend/.env, so tests and scripts can inject
their own values without touching the file. Secrets are never logged or printed.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

REQUIRED_KEYS = (
    "RPC_URL",
    "CHAIN_ID",
    "ADMIN_PRIVATE_KEY",
    "ISSUER_PRIVATE_KEY",
    "ADMIN_API_TOKEN",
    "ISSUER_API_TOKEN",
    "DATABASE_PATH",
    "FLASK_SECRET_KEY",
)


def _resolve(path_value: str) -> str:
    p = Path(path_value)
    return str(p if p.is_absolute() else REPO_ROOT / p)


def load_config(overrides: dict | None = None) -> dict:
    """Builds the app config. `overrides` (used by tests) replaces any value."""
    load_dotenv(BACKEND_DIR / ".env", override=False)
    cfg = {key: os.environ.get(key, "") for key in REQUIRED_KEYS}
    cfg["DEPLOYMENT_FILE"] = os.environ.get("DEPLOYMENT_FILE", "deployments/localhost.json")
    cfg["ABI_FILE"] = str(Path(__file__).resolve().parent / "contract_abi.json")
    cfg["ISSUER_NAME"] = os.environ.get("ISSUER_NAME", "Demo University")
    cfg["CHAIN_TIMEOUT_SECONDS"] = float(os.environ.get("CHAIN_TIMEOUT_SECONDS", "5"))
    # Application log file (scanned by scripts/pii-scan.ts). Empty string disables it.
    cfg["LOG_FILE"] = os.environ.get("LOG_FILE", "backend/instance/app.log")
    # Public demo mode (hosted demo): no tokens for issuing, admin writes disabled,
    # per-browser isolation of issued credentials, rate limits. Off by default.
    cfg["PUBLIC_DEMO"] = os.environ.get("PUBLIC_DEMO", "").strip().lower() in ("1", "true", "yes")
    if overrides:
        cfg.update(overrides)

    missing = [k for k in REQUIRED_KEYS if not str(cfg.get(k, "")).strip()]
    if missing:
        raise RuntimeError(
            "Missing configuration: " + ", ".join(missing)
            + ". Create backend/.env (npx hardhat run scripts/new-dev-env.ts) or copy .env.example."
        )
    cfg["CHAIN_ID"] = int(cfg["CHAIN_ID"])
    cfg["DATABASE_PATH"] = _resolve(cfg["DATABASE_PATH"])
    cfg["DEPLOYMENT_FILE"] = _resolve(cfg["DEPLOYMENT_FILE"])
    if cfg["LOG_FILE"]:
        cfg["LOG_FILE"] = _resolve(cfg["LOG_FILE"])
    return cfg
