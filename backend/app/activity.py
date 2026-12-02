"""Activity API: on-chain registry events (addresses, hashes, tx hashes and org names only)."""
from __future__ import annotations

from flask import Blueprint, current_app, jsonify

from .chain import ChainUnavailable
from .common import json_error

bp = Blueprint("activity", __name__, url_prefix="/api")


@bp.get("/activity")
def activity():
    try:
        events = current_app.extensions["chain"].events()
    except ChainUnavailable:
        return json_error("CHAIN_UNAVAILABLE", "The blockchain could not be reached.", 503)
    return jsonify({"events": events})
