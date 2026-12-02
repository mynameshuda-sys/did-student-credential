"""Shared helpers: JSON errors, token checks, input parsing."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import threading
import time
from collections import defaultdict, deque
from functools import wraps

from flask import current_app, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

MAX_JSON_BYTES = 64 * 1024


def json_error(code: str, message: str, status: int):
    resp = jsonify({"error": code, "message": message})
    resp.status_code = status
    return resp


SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
_rate_hits: dict[tuple[str, str], deque] = defaultdict(deque)
_rate_lock = threading.Lock()


def demo_session_hash() -> str | None:
    """SHA-256 of the browser's X-Demo-Session id (public demo only), or None if absent/invalid."""
    value = request.headers.get("X-Demo-Session", "")
    if not SESSION_RE.match(value):
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def rate_limit(bucket: str, limit: int, window_seconds: int):
    """Decorator: in public demo mode, at most `limit` calls per client IP per window."""

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if current_app.config.get("PUBLIC_DEMO"):
                key = (bucket, request.remote_addr or "?")
                now = time.monotonic()
                with _rate_lock:
                    hits = _rate_hits[key]
                    while hits and now - hits[0] > window_seconds:
                        hits.popleft()
                    if len(hits) >= limit:
                        return json_error("RATE_LIMITED", "Too many requests from your connection. Please wait a few minutes and try again.", 429)
                    hits.append(now)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def require_token(config_key: str, header: str, public: str = "deny"):
    """Decorator: the request must carry the configured token in `header` (constant-time compare).

    In public demo mode the token is not used; instead `public` decides:
      "open"    - anyone may call (read-only routes),
      "session" - anyone with a valid X-Demo-Session browser id may call,
      "deny"    - the action is disabled (403).
    """

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if current_app.config.get("PUBLIC_DEMO"):
                if public == "open":
                    return view(*args, **kwargs)
                if public == "session":
                    if demo_session_hash() is None:
                        return json_error("DEMO_SESSION_REQUIRED", "Reload the page and try again.", 400)
                    return view(*args, **kwargs)
                return json_error("DISABLED_IN_PUBLIC_DEMO",
                                  "This action is turned off in the public demo. Demo University is already registered.", 403)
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
