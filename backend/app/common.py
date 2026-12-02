"""Shared helpers: JSON errors, token checks, input parsing."""
from __future__ import annotations

import hmac
import json
from functools import wraps

from flask import current_app, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

MAX_JSON_BYTES = 64 * 1024


def json_error(code: str, message: str, status: int):
    resp = jsonify({"error": code, "message": message})
    resp.status_code = status
    return resp


def require_token(config_key: str, header: str):
    """Decorator: the request must carry the configured token in `header` (constant-time compare)."""

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            expected = current_app.config.get(config_key) or ""
            supplied = request.headers.get(header, "")
            if not expected or not hmac.compare_digest(supplied.encode(), expected.encode()):
                return json_error("UNAUTHORIZED", f"Missing or wrong {header} header.", 401)
            return view(*args, **kwargs)

        return wrapped

    return decorator


class BadJson(Exception):
    pass


def read_json_object() -> dict:
    """Parses the request body as a JSON object (max 64 KB). Raises BadJson otherwise."""
    if request.content_length is not None and request.content_length > MAX_JSON_BYTES:
        raise BadJson("too large")
    try:
        raw = request.get_data(cache=False)
    except RequestEntityTooLarge as exc:
        raise BadJson("too large") from exc
    if len(raw) > MAX_JSON_BYTES:
        raise BadJson("too large")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise BadJson("not json") from exc
    if not isinstance(data, dict):
        raise BadJson("not an object")
    return data


def clean_str(value, *, max_len: int, min_len: int = 1) -> str | None:
    """Returns a stripped printable string within length limits, or None."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not (min_len <= len(value) <= max_len):
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return None
    return value
