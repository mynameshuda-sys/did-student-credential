"""Wallet API: redeem a one-time claim code. The server deletes its copy on claim."""
from __future__ import annotations

import json

from flask import Blueprint, jsonify

from . import db
from .common import BadJson, json_error, rate_limit, read_json_object
from .issuer import claim_code_hash

bp = Blueprint("wallet", __name__, url_prefix="/api/wallet")


@bp.post("/claim")
@rate_limit("claim", 30, 600)
def claim():
    try:
        body = read_json_object()
    except BadJson:
        return json_error("INVALID_INPUT", "Send a JSON object.", 400)
    code = body.get("claim_code")
    if not isinstance(code, str) or not (4 <= len(code.strip()) <= 32):
        return json_error("INVALID_INPUT", "Enter the claim code you were given.", 400)

    key = claim_code_hash(code)
    conn = db.get_db()
    conn.execute("BEGIN IMMEDIATE")  # make select + delete atomic, so a code works exactly once
    try:
        row = conn.execute(
            "SELECT credential_json, credential_hash, expires_at FROM offers WHERE claim_code_hash = ?", (key,)
        ).fetchone()
        if row is not None:
            conn.execute("DELETE FROM offers WHERE claim_code_hash = ?", (key,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    if row is None:
        db.audit("CLAIM", "FAILED", reason_code="OFFER_NOT_FOUND")
        return json_error("OFFER_NOT_FOUND", "This claim code is not valid or has already been used.", 404)
    if row["expires_at"] < db.now():
        db.audit("CLAIM", "FAILED", row["credential_hash"], "OFFER_EXPIRED")
        return json_error("OFFER_EXPIRED", "This claim code has expired. Ask the issuer for a new one.", 410)
    db.audit("CLAIM", "OK", row["credential_hash"])
    return jsonify({"credential": json.loads(row["credential_json"])})
