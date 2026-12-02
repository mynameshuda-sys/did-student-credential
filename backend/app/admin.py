"""Admin API: register, deactivate and list trusted issuers (X-Admin-Token required)."""
from __future__ import annotations

import re

from flask import Blueprint, current_app, jsonify
from web3 import Web3

from . import db
from .chain import ChainUnavailable, ContractRevert
from .common import BadJson, clean_str, json_error, read_json_object, require_token

bp = Blueprint("admin", __name__, url_prefix="/api/admin")
NAME_RE = re.compile(r"^[A-Za-z0-9 .,&'()\-]{1,64}$")


def _chain():
    return current_app.extensions["chain"]


@bp.get("/issuers")
@require_token("ADMIN_API_TOKEN", "X-Admin-Token", public="open")
def list_issuers():
    try:
        events = _chain().events()
        issuers = []
        for e in events:
            if e["event"] != "IssuerRegistered":
                continue
            info = _chain().get_issuer(e["issuer"])
            issuers.append({
                "address": e["issuer"],
                "name": e.get("name"),
                "active": info["active"],
                "registered_at": info["registered_at"],
                "tx_hash": e["tx_hash"],
            })
    except ChainUnavailable:
        return json_error("CHAIN_UNAVAILABLE", "The blockchain could not be reached.", 503)
    return jsonify({"issuers": issuers})


@bp.post("/issuers")
@require_token("ADMIN_API_TOKEN", "X-Admin-Token")
def register_issuer():
    try:
        body = read_json_object()
    except BadJson:
        return json_error("INVALID_INPUT", "Send a JSON object.", 400)
    address = body.get("address")
    name = clean_str(body.get("name"), max_len=64)
    if not isinstance(address, str) or not Web3.is_address(address):
        return json_error("INVALID_INPUT", "address must be an Ethereum address (0x + 40 hex).", 400)
    if not name or not NAME_RE.match(name):
        return json_error("INVALID_INPUT", "name must be 1-64 letters, digits, spaces or . , & ' ( ) -", 400)
    address = Web3.to_checksum_address(address)
    try:
        tx_hash = _chain().send(current_app.config["ADMIN_PRIVATE_KEY"], "registerIssuer", address, name)
    except ContractRevert as exc:
        db.audit("REGISTER_ISSUER", "FAILED", reason_code=exc.error)
        if exc.error == "IssuerAlreadyRegistered":
            return json_error("ALREADY_REGISTERED", "This address is already registered.", 409)
        if exc.error == "ZeroAddress":
            return json_error("INVALID_INPUT", "The zero address cannot be an issuer.", 400)
        if exc.error == "OwnableUnauthorizedAccount":
            return json_error("NOT_OWNER", "The configured admin key does not own the contract.", 403)
        return json_error("REJECTED", "The contract rejected the request.", 409)
    except ChainUnavailable:
        return json_error("CHAIN_UNAVAILABLE", "The blockchain could not be reached.", 503)
    db.audit("REGISTER_ISSUER", "OK")
    return jsonify({"address": address, "name": name, "tx_hash": tx_hash})


@bp.post("/issuers/<address>/deactivate")
@require_token("ADMIN_API_TOKEN", "X-Admin-Token")
def deactivate_issuer(address: str):
    if not Web3.is_address(address):
        return json_error("INVALID_INPUT", "address must be an Ethereum address.", 400)
    address = Web3.to_checksum_address(address)
    try:
        tx_hash = _chain().send(current_app.config["ADMIN_PRIVATE_KEY"], "deactivateIssuer", address)
    except ContractRevert as exc:
        db.audit("DEACTIVATE_ISSUER", "FAILED", reason_code=exc.error)
        if exc.error == "IssuerNotActive":
            return json_error("NOT_ACTIVE", "This issuer is not registered or already inactive.", 409)
        if exc.error == "OwnableUnauthorizedAccount":
            return json_error("NOT_OWNER", "The configured admin key does not own the contract.", 403)
        return json_error("REJECTED", "The contract rejected the request.", 409)
    except ChainUnavailable:
        return json_error("CHAIN_UNAVAILABLE", "The blockchain could not be reached.", 503)
    db.audit("DEACTIVATE_ISSUER", "OK")
    return jsonify({"address": address, "tx_hash": tx_hash})
