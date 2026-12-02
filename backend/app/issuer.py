"""Issuer API: issue (sign + anchor + one-time offer), revoke, list (X-Issuer-Token required)."""
from __future__ import annotations

import hashlib
import json
import re
import secrets

from flask import Blueprint, current_app, jsonify

from . import credentials as vc
from . import db
from .chain import ChainUnavailable, ContractRevert
from .common import BadJson, clean_str, demo_session_hash, json_error, rate_limit, read_json_object, require_token

bp = Blueprint("issuer", __name__, url_prefix="/api/issuer")

OFFER_TTL_SECONDS = 15 * 60
STUDENT_ID_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,31}$")
TEXT_RE = re.compile(r"^[A-Za-z0-9 .,&'()/\-]+$")
CLAIM_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I to avoid typos


def _chain():
    return current_app.extensions["chain"]


def _session() -> str | None:
    return demo_session_hash() if current_app.config.get("PUBLIC_DEMO") else None


def new_claim_code() -> str:
    raw = "".join(secrets.choice(CLAIM_ALPHABET) for _ in range(12))
    return f"{raw[0:4]}-{raw[4:8]}-{raw[8:12]}"


def claim_code_hash(code: str) -> str:
    normalized = code.strip().upper().replace(" ", "")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _validate_issue(body: dict) -> tuple[dict | None, str | None]:
    holder_did = body.get("holder_did")
    try:
        vc.address_from_did(holder_did)
    except ValueError:
        return None, "holder_did must look like did:ethr:0x7a69:0x<40 hex>."
    label = clean_str(body.get("label"), max_len=60)
    if not label or not TEXT_RE.match(label):
        return None, "label must be 1-60 plain characters (no personal data)."
    student_id = clean_str(body.get("student_id"), max_len=32)
    if not student_id or not STUDENT_ID_RE.match(student_id):
        return None, "student_id must be 3-32 capital letters, digits or '-', e.g. DEMO-0001 (synthetic only)."
    programme = clean_str(body.get("programme"), max_len=80)
    if not programme or not TEXT_RE.match(programme):
        return None, "programme must be 1-80 plain characters."
    status = body.get("enrollment_status")
    if status not in vc.ENROLLMENT_STATUSES:
        return None, "enrollment_status must be one of: " + ", ".join(vc.ENROLLMENT_STATUSES) + "."
    valid_days = body.get("valid_days", 365)
    if not isinstance(valid_days, int) or isinstance(valid_days, bool) or not (1 <= valid_days <= 1825):
        return None, "valid_days must be a whole number from 1 to 1825."
    return {
        "holder_did": holder_did,
        "label": label,
        "student_id": student_id,
        "programme": programme,
        "enrollment_status": status,
        "valid_days": valid_days,
    }, None


@bp.post("/credentials")
@require_token("ISSUER_API_TOKEN", "X-Issuer-Token", public="session")
@rate_limit("issue", 10, 600)
def issue_credential():
    try:
        body = read_json_object()
    except BadJson:
        return json_error("INVALID_INPUT", "Send a JSON object.", 400)
    fields, problem = _validate_issue(body)
    if problem:
        return json_error("INVALID_INPUT", problem, 400)

    cfg = current_app.config
    chain = _chain()
    try:
        if not chain.is_trusted_issuer(cfg["ISSUER_ADDRESS"]):
            return json_error("ISSUER_NOT_TRUSTED", "This issuer is not on the trusted list. Ask the admin to register it.", 403)
    except ChainUnavailable:
        return json_error("CHAIN_UNAVAILABLE", "The blockchain could not be reached.", 503)

    valid_from, valid_until = vc.default_validity(fields["valid_days"])
    unsigned = vc.build_credential(
        issuer_address=cfg["ISSUER_ADDRESS"],
        holder_did=fields["holder_did"],
        student_id=fields["student_id"],
        institution=cfg["ISSUER_NAME"],
        programme=fields["programme"],
        enrollment_status=fields["enrollment_status"],
        valid_from=valid_from,
        valid_until=valid_until,
    )
    signed = vc.sign_credential(unsigned, cfg["ISSUER_PRIVATE_KEY"])
    h = signed["proof"]["credentialHash"]

    try:
        tx_hash = chain.send(cfg["ISSUER_PRIVATE_KEY"], "issueCredential", bytes.fromhex(h[2:]))
    except ContractRevert as exc:
        db.audit("ISSUE", "FAILED", h, exc.error)
        if exc.error == "NotTrustedIssuer":
            return json_error("ISSUER_NOT_TRUSTED", "This issuer is not on the trusted list.", 403)
        return json_error("REJECTED", "The contract rejected the credential.", 409)
    except ChainUnavailable:
        return json_error("CHAIN_UNAVAILABLE", "The blockchain could not be reached.", 503)

    code = new_claim_code()
    created = db.now()
    conn = db.get_db()
    conn.execute(
        "INSERT INTO issued_index (credential_hash, label, holder_did, tx_hash, issued_at, demo_session) VALUES (?, ?, ?, ?, ?, ?)",
        (h, fields["label"], fields["holder_did"], tx_hash, created, _session()),
    )
    conn.execute(
        "INSERT INTO offers (claim_code_hash, credential_json, credential_hash, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
        (claim_code_hash(code), json.dumps(signed), h, created, created + OFFER_TTL_SECONDS),
    )
    conn.commit()
    db.audit("ISSUE", "OK", h)
    return jsonify({
        "claim_code": code,
        "credential_hash": h,
        "tx_hash": tx_hash,
        "expires_at": created + OFFER_TTL_SECONDS,
    })


@bp.get("/credentials")
@require_token("ISSUER_API_TOKEN", "X-Issuer-Token", public="session")
def list_credentials():
    cols = "credential_hash, label, holder_did, tx_hash, issued_at, status, revoke_tx_hash, revoked_at"
    if current_app.config.get("PUBLIC_DEMO"):
        # Public demo: each browser sees only the credentials it issued itself.
        rows = db.get_db().execute(
            f"SELECT {cols} FROM issued_index WHERE demo_session = ? ORDER BY issued_at DESC", (_session(),)
        ).fetchall()
    else:
        rows = db.get_db().execute(f"SELECT {cols} FROM issued_index ORDER BY issued_at DESC").fetchall()
    return jsonify({"credentials": [dict(r) for r in rows]})


@bp.post("/credentials/<credential_hash>/revoke")
@require_token("ISSUER_API_TOKEN", "X-Issuer-Token", public="session")
@rate_limit("revoke", 20, 600)
def revoke_credential(credential_hash: str):
    if not vc.HASH_RE.match(credential_hash):
        return json_error("INVALID_INPUT", "credential hash must be 0x + 64 hex characters.", 400)
    h = credential_hash.lower()
    if current_app.config.get("PUBLIC_DEMO"):
        owned = db.get_db().execute(
            "SELECT 1 FROM issued_index WHERE credential_hash = ? AND demo_session = ?", (h, _session())
        ).fetchone()
        if owned is None:
            return json_error("NOT_YOUR_CREDENTIAL", "In the public demo you can only revoke credentials issued from this browser.", 403)
    try:
        tx_hash = _chain().send(current_app.config["ISSUER_PRIVATE_KEY"], "revokeCredential", bytes.fromhex(h[2:]))
    except ContractRevert as exc:
        db.audit("REVOKE", "FAILED", h, exc.error)
        if exc.error == "CredentialNotActive":
            return json_error("NOT_ACTIVE", "This credential is unknown or already revoked.", 409)
        if exc.error == "NotCredentialIssuer":
            return json_error("NOT_CREDENTIAL_ISSUER", "Only the issuer that anchored this credential can revoke it.", 403)
        return json_error("REJECTED", "The contract rejected the request.", 409)
    except ChainUnavailable:
        return json_error("CHAIN_UNAVAILABLE", "The blockchain could not be reached.", 503)
    conn = db.get_db()
    conn.execute(
        "UPDATE issued_index SET status = 'Revoked', revoke_tx_hash = ?, revoked_at = ? WHERE credential_hash = ?",
        (tx_hash, db.now(), h),
    )
    conn.commit()
    db.audit("REVOKE", "OK", h)
    return jsonify({"credential_hash": h, "tx_hash": tx_hash})
