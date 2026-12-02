"""SQLite storage for non-sensitive application data.

Tables: offers (one-time claim offers, deleted on claim), issued_index (what the issuer
issued, no student details), verifier_requests (nonces), audit_log (no personal data).
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS offers (
  claim_code_hash TEXT PRIMARY KEY,
  credential_json TEXT NOT NULL,
  credential_hash TEXT NOT NULL,
  created_at      INTEGER NOT NULL,
  expires_at      INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS issued_index (
  credential_hash TEXT PRIMARY KEY,
  label           TEXT NOT NULL,
  holder_did      TEXT NOT NULL,
  tx_hash         TEXT NOT NULL,
  issued_at       INTEGER NOT NULL,
  status          TEXT NOT NULL DEFAULT 'Active',
  revoke_tx_hash  TEXT,
  revoked_at      INTEGER,
  demo_session    TEXT
);
CREATE TABLE IF NOT EXISTS verifier_requests (
  id               TEXT PRIMARY KEY,
  verifier_name    TEXT NOT NULL,
  requested_claims TEXT NOT NULL,
  nonce            TEXT NOT NULL,
  created_at       INTEGER NOT NULL,
  expires_at       INTEGER NOT NULL,
  used_at          INTEGER
);
CREATE TABLE IF NOT EXISTS audit_log (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  ts          INTEGER NOT NULL,
  event       TEXT NOT NULL,
  hash_prefix TEXT,
  result      TEXT NOT NULL,
  reason_code TEXT
);
"""


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        conn.executescript(SCHEMA)
        # Databases created before the public demo mode lack this column.
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(issued_index)")}
        if "demo_session" not in columns:
            conn.execute("ALTER TABLE issued_index ADD COLUMN demo_session TEXT")


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        path = current_app.config["DATABASE_PATH"]
        if not Path(path).exists():
            # The file was moved away while the app was running (dev-up.ps1 sets the old
            # database aside when it redeploys the contract). Recreate the tables.
            init_db(path)
        g.db = connect(path)
    return g.db


def close_db(_exc=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def now() -> int:
    return int(time.time())


def audit(event: str, result: str, credential_hash: str | None = None, reason_code: str | None = None) -> None:
    """Writes one audit row. Only the first 10 characters of a hash are kept; never personal data."""
    prefix = credential_hash[:10] if credential_hash else None
    db = get_db()
    db.execute(
        "INSERT INTO audit_log (ts, event, hash_prefix, result, reason_code) VALUES (?, ?, ?, ?, ?)",
        (now(), event, prefix, result, reason_code),
    )
    db.commit()
    current_app.logger.info("audit event=%s result=%s reason=%s hash=%s", event, result, reason_code, prefix)
