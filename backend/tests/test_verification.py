"""Phase 6 tests: verification happy path and every failure reason code."""
from __future__ import annotations

import copy
import json
import secrets
from datetime import datetime, timedelta, timezone

import pytest
from eth_account import Account

from backend.app import credentials as vc
from backend.app.verification import MESSAGES

from .conftest import ISSUER_TOKEN, Holder, claim_via_api, issue_via_api, new_key

ALL_CODES = [
    "OK", "MALFORMED", "MISSING_CREDENTIAL", "SCHEMA_INVALID", "EXPIRED", "NOT_YET_VALID", "BAD_SIGNATURE",
    "UNTRUSTED_ISSUER", "NOT_ANCHORED", "REVOKED", "HOLDER_MISMATCH", "HOLDER_PROOF_INVALID", "REQUEST_UNKNOWN",
    "REQUEST_EXPIRED", "REQUEST_REPLAYED", "CHAIN_UNAVAILABLE", "INTERNAL_ERROR",
]


# ----- helpers -------------------------------------------------------------------------

def new_request(client, claims=("enrollmentStatus", "institution")) -> dict:
    r = client.post("/api/verifier/requests", json={"verifier_name": "Demo Library", "requested_claims": list(claims)})
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def present(client, presentation) -> dict:
    body = presentation if isinstance(presentation, (str, bytes)) else json.dumps(presentation)
    r = client.post("/api/verifier/presentations", data=body, content_type="application/json")
    assert r.status_code == 200
    return r.get_json()


def check_only(client, credential) -> dict:
    body = credential if isinstance(credential, (str, bytes)) else json.dumps(credential)
    r = client.post("/api/verifier/check-credential", data=body, content_type="application/json")
    assert r.status_code == 200
    return r.get_json()


def issued_credential(client) -> tuple[Holder, dict]:
    holder = Holder()
    issued = issue_via_api(client, holder.did)
    return holder, claim_via_api(client, issued["claim_code"])


def signed_credential(chain_env, holder: Holder, *, issuer_key=None, valid_from=None, valid_until=None, anchor=True) -> dict:
    issuer_key = issuer_key or chain_env.issuer_key
    start = valid_from or datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=1)
    end = valid_until or start + timedelta(days=365)
    cred = vc.build_credential(
        issuer_address=Account.from_key(issuer_key).address, holder_did=holder.did, student_id="DEMO-0002",
        institution="Demo University", programme="BSc Computer Science", enrollment_status="enrolled",
        valid_from=start, valid_until=end,
    )
    signed = vc.sign_credential(cred, issuer_key)
    if anchor:
        chain_env.call(issuer_key, "issueCredential", bytes.fromhex(signed["proof"]["credentialHash"][2:]))
    return signed


def assert_denied(result, code):
    assert result["access"] == "denied", result
    assert result["reason_code"] == code, result
    assert result["message"] == MESSAGES[code]
    assert result["disclosed"] == {}


# ----- happy path ------------------------------------------------------------------------

def test_valid_presentation_is_granted_with_only_requested_claims(client):
    holder, cred = issued_credential(client)
    req = new_request(client, ("enrollmentStatus", "institution"))
    result = present(client, holder.present(cred, req))
    assert result["access"] == "granted"
    assert result["reason_code"] == "OK"
    assert result["disclosed"] == {"enrollmentStatus": "enrolled", "institution": "Demo University"}
    assert "studentId" not in json.dumps(result)  # not requested -> not returned
    assert [c["status"] for c in result["checks"]] == ["pass"] * 7


def test_verifier_page_can_fetch_the_decision(client):
    holder, cred = issued_credential(client)
    req = new_request(client)
    pending = client.get(f"/api/verifier/requests/{req['request_id']}/result").get_json()
    assert pending["status"] == "pending"
    present(client, holder.present(cred, req))
    decided = client.get(f"/api/verifier/requests/{req['request_id']}/result").get_json()
    assert decided["status"] == "decided"
    assert decided["result"]["access"] == "granted"


# ----- format and schema -------------------------------------------------------------------

@pytest.mark.parametrize("body", [b"not json at all", b"[1, 2, 3]", b"\xff\xfe", b""])
def test_malformed_input(client, body):
    result = present(client, body)
    assert_denied(result, "MALFORMED")


def test_oversized_input_is_malformed_without_stack_trace(client):
    big = json.dumps({"type": "StudentPresentation", "pad": "x" * 100_000})
    r = client.post("/api/verifier/presentations", data=big, content_type="application/json")
    text = r.get_data(as_text=True)
    assert "Traceback" not in text
    assert r.get_json()["reason_code"] == "MALFORMED"


@pytest.mark.parametrize("missing", [None, {}, ""])
def test_missing_credential(client, missing):
    holder = Holder()
    req = new_request(client)
    pres = {"type": "StudentPresentation", "holder": holder.did, "requestId": req["request_id"], "nonce": req["nonce"]}
    if missing is not None:
        pres["verifiableCredential"] = missing
    assert_denied(present(client, pres), "MISSING_CREDENTIAL")


@pytest.mark.parametrize("mutate", [
    lambda c: c["credentialSubject"].pop("studentId"),
    lambda c: c.pop("issuer"),
    lambda c: c.__setitem__("@context", ["https://example.org"]),
    lambda c: c.__setitem__("validUntil", "next year"),
    lambda c: c.pop("proof"),
    lambda c: c["proof"].__setitem__("proofValue", "0x1234"),
])
def test_schema_invalid_credential(client, mutate):
    holder, cred = issued_credential(client)
    bad = copy.deepcopy(cred)
    mutate(bad)
    assert_denied(present(client, holder.present(bad, new_request(client))), "SCHEMA_INVALID")


def test_schema_invalid_presentation_envelope(client):
    holder, cred = issued_credential(client)
    pres = holder.present(cred, new_request(client))
    pres["requestId"] = "not a request id!"
    assert_denied(present(client, pres), "SCHEMA_INVALID")


# ----- validity window ------------------------------------------------------------------------

def test_expired_credential(client, chain_env):
    holder = Holder()
    past = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=400)
    cred = signed_credential(chain_env, holder, valid_from=past, valid_until=past + timedelta(days=30))
    assert_denied(present(client, holder.present(cred, new_request(client))), "EXPIRED")


def test_not_yet_valid_credential(client, chain_env):
    holder = Holder()
    future = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=10)
    cred = signed_credential(chain_env, holder, valid_from=future)
    assert_denied(present(client, holder.present(cred, new_request(client))), "NOT_YET_VALID")


# ----- signature, issuer, chain status -----------------------------------------------------------

def test_modified_credential_has_bad_signature(client):
    holder, cred = issued_credential(client)
    tampered = copy.deepcopy(cred)
    tampered["credentialSubject"]["enrollmentStatus"] = "graduated"
    result = present(client, holder.present(tampered, new_request(client)))
    assert_denied(result, "BAD_SIGNATURE")
    assert [c["status"] for c in result["checks"][:4]] == ["pass", "pass", "pass", "fail"]


def test_signature_by_unregistered_key_is_untrusted_issuer(client, chain_env):
    holder = Holder()
    rogue = new_key()
    cred = signed_credential(chain_env, holder, issuer_key=rogue, anchor=False)
    assert_denied(present(client, holder.present(cred, new_request(client))), "UNTRUSTED_ISSUER")


def test_trusted_issuer_but_never_anchored(client, chain_env):
    holder = Holder()
    cred = signed_credential(chain_env, holder, anchor=False)
    result = present(client, holder.present(cred, new_request(client)))
    assert_denied(result, "NOT_ANCHORED")
    assert result["checks"][5]["status"] == "fail"
    assert result["checks"][4]["status"] == "pass"


def test_revoked_credential(client):
    holder, cred = issued_credential(client)
    h = cred["proof"]["credentialHash"]
    r = client.post(f"/api/issuer/credentials/{h}/revoke", headers={"X-Issuer-Token": ISSUER_TOKEN})
    assert r.status_code == 200
    assert r.get_json()["tx_hash"].startswith("0x")
    assert_denied(present(client, holder.present(cred, new_request(client))), "REVOKED")


def test_revoke_twice_is_rejected(client):
    _, cred = issued_credential(client)
    h = cred["proof"]["credentialHash"]
    assert client.post(f"/api/issuer/credentials/{h}/revoke", headers={"X-Issuer-Token": ISSUER_TOKEN}).status_code == 200
    again = client.post(f"/api/issuer/credentials/{h}/revoke", headers={"X-Issuer-Token": ISSUER_TOKEN})
    assert again.status_code == 409
    assert again.get_json()["error"] == "NOT_ACTIVE"


# ----- request and holder proof --------------------------------------------------------------------

def test_unknown_request(client):
    holder, cred = issued_credential(client)
    fake = {"request_id": "req_" + secrets.token_urlsafe(12), "nonce": "0x" + secrets.token_hex(32)}
    assert_denied(present(client, holder.present(cred, fake)), "REQUEST_UNKNOWN")


def test_expired_request(client, app):
    holder, cred = issued_credential(client)
    req = new_request(client)
    with app.app_context():
        from backend.app import db
        conn = db.get_db()
        conn.execute("UPDATE verifier_requests SET expires_at = ? WHERE id = ?", (db.now() - 1, req["request_id"]))
        conn.commit()
    assert_denied(present(client, holder.present(cred, req)), "REQUEST_EXPIRED")


def test_replayed_presentation(client):
    holder, cred = issued_credential(client)
    pres = holder.present(cred, new_request(client))
    assert present(client, pres)["access"] == "granted"
    assert_denied(present(client, pres), "REQUEST_REPLAYED")


def test_presentation_signed_by_a_different_holder_key(client):
    holder, cred = issued_credential(client)
    thief = Holder()
    pres = holder.present(cred, new_request(client), signing_key=thief.key)
    assert_denied(present(client, pres), "HOLDER_MISMATCH")


def test_copied_credential_presented_under_another_did(client):
    _, cred = issued_credential(client)
    thief = Holder()
    assert_denied(present(client, thief.present(cred, new_request(client))), "HOLDER_MISMATCH")


def test_missing_holder_proof(client):
    holder, cred = issued_credential(client)
    pres = holder.present(cred, new_request(client))
    del pres["holderProof"]
    assert_denied(present(client, pres), "HOLDER_PROOF_INVALID")


def test_wrong_nonce(client):
    holder, cred = issued_credential(client)
    req = new_request(client)
    pres = holder.present(cred, dict(req, nonce="0x" + secrets.token_hex(32)))
    assert_denied(present(client, pres), "HOLDER_PROOF_INVALID")


def test_failed_attempt_does_not_burn_the_request(client):
    holder, cred = issued_credential(client)
    req = new_request(client)
    assert_denied(present(client, holder.present(cred, req, signing_key=Holder().key)), "HOLDER_MISMATCH")
    assert present(client, holder.present(cred, req))["access"] == "granted"


# ----- fail closed ------------------------------------------------------------------------------------

def test_chain_unreachable_is_denied(chain_env, tmp_path):
    from backend.app import create_app
    from .conftest import free_port
    app = create_app(chain_env.config(tmp_path, RPC_URL=f"http://127.0.0.1:{free_port()}", CHAIN_TIMEOUT_SECONDS=1))
    client = app.test_client()
    holder = Holder()
    cred = signed_credential(chain_env, holder)  # valid and anchored on the real test chain
    result = present(client, holder.present(cred, new_request(client)))
    assert_denied(result, "CHAIN_UNAVAILABLE")


def test_unexpected_error_is_denied(client, app, monkeypatch):
    holder, cred = issued_credential(client)
    req = new_request(client)

    def boom(*_a, **_k):
        raise ValueError("simulated bug")

    monkeypatch.setattr(app.extensions["chain"], "is_trusted_issuer", boom)
    result = present(client, holder.present(cred, req))
    assert_denied(result, "INTERNAL_ERROR")
    assert "simulated bug" not in json.dumps(result)


# ----- credential-only check ---------------------------------------------------------------------------

def test_check_credential_valid_is_not_an_access_decision(client):
    _, cred = issued_credential(client)
    result = check_only(client, cred)
    assert result["credential_valid"] is True
    assert result["reason_code"] == "OK"
    assert "access" not in result
    assert "access needs a full presentation" in result["note"]


def test_check_credential_tampered_fake_revoked(client, chain_env):
    _, cred = issued_credential(client)
    tampered = copy.deepcopy(cred)
    tampered["credentialSubject"]["programme"] = "MD Medicine"
    assert check_only(client, tampered)["reason_code"] == "BAD_SIGNATURE"
    fake = signed_credential(chain_env, Holder(), issuer_key=new_key(), anchor=False)
    assert check_only(client, fake)["reason_code"] == "UNTRUSTED_ISSUER"
    client.post(f"/api/issuer/credentials/{cred['proof']['credentialHash']}/revoke", headers={"X-Issuer-Token": ISSUER_TOKEN})
    revoked = check_only(client, cred)
    assert revoked["reason_code"] == "REVOKED"
    assert revoked["credential_valid"] is False
    assert check_only(client, b"{nope")["reason_code"] == "MALFORMED"


# ----- privacy of logs and responses -----------------------------------------------------------------

def test_audit_log_holds_only_hash_prefix_and_codes(client, app):
    holder, cred = issued_credential(client)
    present(client, holder.present(cred, new_request(client)))
    with app.app_context():
        from backend.app import db
        rows = [dict(r) for r in db.get_db().execute("SELECT * FROM audit_log").fetchall()]
    assert rows
    dump = json.dumps(rows)
    for value in ("DEMO-0001", "BSc Computer Science", holder.did, cred["proof"]["credentialHash"], cred["id"]):
        assert value not in dump
    assert all(r["hash_prefix"] is None or len(r["hash_prefix"]) == 10 for r in rows)
    assert {"VERIFY", "ISSUE", "CLAIM"} <= {r["event"] for r in rows}


def test_message_catalogue_is_complete():
    assert set(ALL_CODES) == set(MESSAGES)
    assert all(MESSAGES[c].endswith(".") for c in ALL_CODES)


def test_request_rejects_unknown_claims(client):
    r = client.post("/api/verifier/requests", json={"verifier_name": "Demo Library", "requested_claims": ["password"]})
    assert r.status_code == 400
    r = client.post("/api/verifier/requests", json={"verifier_name": "Demo Library", "requested_claims": []})
    assert r.status_code == 400


def test_activity_shows_events_without_personal_data(client):
    holder, cred = issued_credential(client)
    events = client.get("/api/activity").get_json()["events"]
    names = {e["event"] for e in events}
    assert {"IssuerRegistered", "CredentialIssued"} <= names
    dump = json.dumps(events)
    assert "DEMO-0001" not in dump and holder.did not in dump
