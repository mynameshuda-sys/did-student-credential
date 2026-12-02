"""Verifier API: create requests (one-time nonce), verify presentations, check bare credentials.

Data minimisation: responses carry only the requested claims; the audit log and the
application log carry only the result, reason code and a 10-character hash prefix.
"""
from __future__ import annotations

import json
import re
import secrets
import threading
import time

from flask import Blueprint, current_app, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

from . import db
from .common import BadJson, clean_str, json_error, rate_limit, read_json_object
from .verification import MESSAGES, REQUESTABLE_CLAIMS, check_credential_only, verify_presentation

bp = Blueprint("verifier", __name__, url_prefix="/api/verifier")

REQUEST_TTL_SECONDS = 5 * 60
NAME_RE = re.compile(r"^[A-Za-z0-9 .,&'()\-]{1,60}$")

# Latest decision per request, kept in memory only (not in SQLite) so the verifier page can
# show it. Entries expire after RESULT_TTL_SECONDS.
RESULT_TTL_SECONDS = 15 * 60
_results: dict[str, tuple[float, dict]] = {}
_results_lock = threading.Lock()


def _store_result(request_id: str, result: dict) -> None:
    with _results_lock:
        now = time.time()
        for rid in [r for r, (t, _) in _results.items() if now - t > RESULT_TTL_SECONDS]:
            _results.pop(rid, None)
        _results[request_id] = (now, result)


def _get_result(request_id: str) -> dict | None:
    with _results_lock:
        item = _results.get(request_id)
    if item and time.time() - item[0] <= RESULT_TTL_SECONDS:
        return item[1]
    return None


class RequestStore:
    """SQLite-backed view of verifier requests, used by verify_presentation."""

    def __init__(self, conn):
        self.conn = conn

    def get(self, request_id: str):
        row = self.conn.execute(
            "SELECT id, verifier_name, requested_claims, nonce, expires_at, used_at FROM verifier_requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if row is None:
            return None
        out = dict(row)
        out["requested_claims"] = json.loads(out["requested_claims"])
        return out

    def mark_used(self, request_id: str, ts: int) -> bool:
        cur = self.conn.execute(
            "UPDATE verifier_requests SET used_at = ? WHERE id = ? AND used_at IS NULL", (ts, request_id)
        )
        self.conn.commit()
        return cur.rowcount == 1


def _raw_body() -> bytes | None:
    try:
        return request.get_data(cache=False)
    except RequestEntityTooLarge:
        return None


def _request_status(row) -> str:
    if row["used_at"] is not None:
        return "used"
    if row["expires_at"] < db.now():
        return "expired"
    return "pending"


@bp.post("/requests")
@rate_limit("request", 60, 600)
def create_request():
    try:
        body = read_json_object()
    except BadJson:
        return json_error("INVALID_INPUT", "Send a JSON object.", 400)
    name = clean_str(body.get("verifier_name"), max_len=60)
    if not name or not NAME_RE.match(name):
        return json_error("INVALID_INPUT", "verifier_name must be 1-60 plain characters.", 400)
    claims = body.get("requested_claims")
    if (not isinstance(claims, list) or not claims or len(set(claims)) != len(claims)
            or not all(c in REQUESTABLE_CLAIMS for c in claims)):
        return json_error("INVALID_INPUT", "requested_claims must be a non-empty list from: " + ", ".join(REQUESTABLE_CLAIMS), 400)
    request_id = "req_" + secrets.token_urlsafe(12)
    nonce = "0x" + secrets.token_hex(32)
    created = db.now()
    conn = db.get_db()
    conn.execute(
        "INSERT INTO verifier_requests (id, verifier_name, requested_claims, nonce, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
        (request_id, name, json.dumps(claims), nonce, created, created + REQUEST_TTL_SECONDS),
    )
    conn.commit()
    db.audit("REQUEST", "OK")
    return jsonify({
        "request_id": request_id,
        "verifier_name": name,
        "requested_claims": claims,
        "nonce": nonce,
        "expires_at": created + REQUEST_TTL_SECONDS,
    })


@bp.get("/requests/<request_id>")
def get_request(request_id: str):
    row = RequestStore(db.get_db()).get(request_id)
    if row is None:
        return json_error("REQUEST_UNKNOWN", MESSAGES["REQUEST_UNKNOWN"], 404)
    return jsonify({
        "request_id": row["id"],
        "verifier_name": row["verifier_name"],
        "requested_claims": row["requested_claims"],
        "nonce": row["nonce"],
        "expires_at": row["expires_at"],
        "status": _request_status(row),
    })


@bp.get("/requests/<request_id>/result")
def get_result(request_id: str):
    row = RequestStore(db.get_db()).get(request_id)
    if row is None:
        return json_error("REQUEST_UNKNOWN", MESSAGES["REQUEST_UNKNOWN"], 404)
    result = _get_result(request_id)
    if result is None:
        return jsonify({"status": _request_status(row) if _request_status(row) != "used" else "pending"})
    return jsonify({"status": "decided", "result": result})


@bp.post("/presentations")
@rate_limit("present", 60, 600)
def present():
    raw = _raw_body()
    try:
        store = RequestStore(db.get_db())
        result, h, request_id = verify_presentation(raw, current_app.extensions["chain"], store)
    except Exception:
        # Fail closed even if something outside the checks breaks (e.g. the database).
        current_app.logger.error("verification crashed; denying")
        result = {"access": "denied", "reason_code": "INTERNAL_ERROR", "message": MESSAGES["INTERNAL_ERROR"], "checks": [], "disclosed": {}}
        h, request_id = None, None
    try:
        db.audit("VERIFY", result["access"].upper(), h, result["reason_code"])
    except Exception:
        current_app.logger.error("audit write failed")
    if request_id and store_known(request_id):
        _store_result(request_id, result)
    return jsonify(result)


def store_known(request_id: str) -> bool:
    try:
        return RequestStore(db.get_db()).get(request_id) is not None
    except Exception:
        return False


@bp.post("/check-credential")
@rate_limit("check", 60, 600)
def check_credential():
    raw = _raw_body()
    try:
        result, h = check_credential_only(raw, current_app.extensions["chain"])
    except Exception:
        current_app.logger.error("credential check crashed")
        result = {"credential_valid": False, "reason_code": "INTERNAL_ERROR", "message": MESSAGES["INTERNAL_ERROR"], "checks": []}
        h = None
    try:
        db.audit("CHECK", "VALID" if result["credential_valid"] else "INVALID", h, result["reason_code"])
    except Exception:
        current_app.logger.error("audit write failed")
    return jsonify(result)
