"""Phase 5 tests: canonicalization, hashing, signing, claim codes, tokens, headers."""
from __future__ import annotations

import copy
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone

import jcs
import pytest
from eth_account import Account

from backend.app import credentials as vc

from .conftest import ADMIN_TOKEN, ISSUER_TOKEN, REPO, Holder, claim_via_api, issue_via_api, new_key


def sample_credential(issuer_key: str) -> dict:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return vc.build_credential(
        issuer_address=Account.from_key(issuer_key).address,
        holder_did=Holder().did,
        student_id="DEMO-0001",
        institution="Demo University",
        programme="BSc Computer Science",
        enrollment_status="enrolled",
        valid_from=start,
        valid_until=start + timedelta(days=365),
    )


# ----- canonicalization and hashing -----------------------------------------------

def test_canonicalization_is_deterministic_regardless_of_key_order():
    cred = sample_credential(new_key())
    reordered = json.loads(json.dumps(cred, sort_keys=True))  # different insertion order
    reordered["credentialSubject"] = dict(reversed(list(cred["credentialSubject"].items())))
    assert list(reordered) != list(cred)
    assert vc.canonical_bytes(cred) == vc.canonical_bytes(reordered)
    assert vc.credential_hash(cred) == vc.credential_hash(reordered)


def test_hash_ignores_the_proof_property():
    key = new_key()
    cred = sample_credential(key)
    signed = vc.sign_credential(cred, key)
    assert vc.credential_hash(signed) == vc.credential_hash(cred) == signed["proof"]["credentialHash"]


@pytest.mark.parametrize("path,new_value", [
    (("id",), "urn:uuid:00000000-0000-4000-8000-000000000000"),
    (("issuer",), "did:ethr:0x7a69:0x0000000000000000000000000000000000000001"),
    (("validFrom",), "2026-01-02T00:00:00Z"),
    (("validUntil",), "2030-01-01T00:00:00Z"),
    (("credentialSubject", "id"), "did:ethr:0x7a69:0x0000000000000000000000000000000000000002"),
    (("credentialSubject", "studentId"), "DEMO-0002"),
    (("credentialSubject", "institution"), "Other University"),
    (("credentialSubject", "programme"), "BA History"),
    (("credentialSubject", "enrollmentStatus"), "graduated"),
])
def test_hash_changes_if_any_field_changes(path, new_value):
    cred = sample_credential(new_key())
    original = vc.credential_hash(cred)
    changed = copy.deepcopy(cred)
    target = changed
    for p in path[:-1]:
        target = target[p]
    target[path[-1]] = new_value
    assert vc.credential_hash(changed) != original


def test_every_credential_gets_a_fresh_random_id():
    key = new_key()
    ids = {sample_credential(key)["id"] for _ in range(50)}
    assert len(ids) == 50
    assert all(vc.UUID_URN_RE.match(i) for i in ids)


# ----- signing ------------------------------------------------------------------

def test_sign_then_recover_returns_the_issuer_address():
    key = new_key()
    signed = vc.sign_credential(sample_credential(key), key)
    assert vc.recover_signer(signed["proof"]["credentialHash"], signed["proof"]["proofValue"]) == Account.from_key(key).address


def test_tampered_credential_recovers_a_different_address():
    key = new_key()
    signed = vc.sign_credential(sample_credential(key), key)
    tampered = copy.deepcopy(signed)
    tampered["credentialSubject"]["enrollmentStatus"] = "graduated"
    recovered = vc.recover_signer(vc.credential_hash(tampered), tampered["proof"]["proofValue"])
    assert recovered != Account.from_key(key).address


def test_did_parsing():
    addr = Account.from_key(new_key()).address
    assert vc.address_from_did(vc.did_for(addr)) == addr
    for bad in ["did:ethr:0x1:" + addr, "did:example:123", addr, "", None, "did:ethr:0x7a69:0x123"]:
        with pytest.raises(ValueError):
            vc.address_from_did(bad)


def test_holder_payload_hash_matches_the_browser_recipe():
    """The wallet builds the payload with sorted-key JSON.stringify + ethers.keccak256.
    Run that exact recipe in Node with the same ethers package and compare with jcs."""
    payload = vc.holder_payload("0x" + "ab" * 32, Holder().did, "0x" + "cd" * 32, "req_AbC-123_xyz")
    script = (
        "const {ethers}=require('ethers');"
        "const o=JSON.parse(process.argv[1]);"
        "const s='{'+Object.keys(o).sort().map(k=>JSON.stringify(k)+':'+JSON.stringify(o[k])).join(',')+'}';"
        "process.stdout.write(JSON.stringify({s, h: ethers.keccak256(ethers.toUtf8Bytes(s))}));"
    )
    node = "node.exe" if os.name == "nt" else "node"
    out = subprocess.run([node, "-e", script, json.dumps(payload)], cwd=REPO, capture_output=True, text=True, check=True)
    js = json.loads(out.stdout)
    assert js["s"].encode("utf-8") == jcs.canonicalize(payload)
    assert js["h"] == vc.holder_payload_hash(payload)


# ----- claim codes (need the chain) ------------------------------------------------

def test_claim_code_works_once_then_fails(client):
    holder = Holder()
    issued = issue_via_api(client, holder.did)
    cred = claim_via_api(client, issued["claim_code"])
    assert cred["credentialSubject"]["id"] == holder.did
    assert cred["proof"]["credentialHash"] == issued["credential_hash"]
    again = client.post("/api/wallet/claim", json={"claim_code": issued["claim_code"]})
    assert again.status_code == 404
    assert again.get_json()["error"] == "OFFER_NOT_FOUND"


def test_server_deletes_its_copy_on_claim(client, app):
    issued = issue_via_api(client, Holder().did)
    claim_via_api(client, issued["claim_code"])
    with app.app_context():
        from backend.app import db
        rows = db.get_db().execute("SELECT COUNT(*) FROM offers WHERE credential_hash = ?", (issued["credential_hash"],)).fetchone()[0]
    assert rows == 0


def test_claim_code_is_case_and_space_insensitive(client):
    issued = issue_via_api(client, Holder().did)
    claim_via_api(client, "  " + issued["claim_code"].lower() + " ")


def test_expired_offer_fails(client, app):
    issued = issue_via_api(client, Holder().did)
    with app.app_context():
        from backend.app import db
        conn = db.get_db()
        conn.execute("UPDATE offers SET expires_at = ? WHERE credential_hash = ?", (db.now() - 1, issued["credential_hash"]))
        conn.commit()
    r = client.post("/api/wallet/claim", json={"claim_code": issued["claim_code"]})
    assert r.status_code == 410
    assert r.get_json()["error"] == "OFFER_EXPIRED"


def test_claim_codes_are_stored_hashed_not_in_plain_text(client, app):
    issued = issue_via_api(client, Holder().did)
    with app.app_context():
        from backend.app import db
        row = db.get_db().execute("SELECT claim_code_hash FROM offers WHERE credential_hash = ?", (issued["credential_hash"],)).fetchone()
    assert issued["claim_code"] not in row["claim_code_hash"]
    assert len(row["claim_code_hash"]) == 64


def test_issued_credential_is_anchored_active_on_chain(client, chain_env):
    issued = issue_via_api(client, Holder().did)
    status = chain_env.registry().functions.getCredentialStatus(bytes.fromhex(issued["credential_hash"][2:])).call()
    assert status[0] == 1  # Active
    assert status[1] == Account.from_key(chain_env.issuer_key).address


def test_database_file_moved_away_while_running_is_recreated(client, app):
    """dev-up.ps1 renames app.db when it redeploys; a running app must keep working."""
    import os
    issue_via_api(client, Holder().did)
    os.replace(app.config["DATABASE_PATH"], app.config["DATABASE_PATH"] + ".old")
    issue_via_api(client, Holder().did)  # asserts HTTP 200 inside


# ----- tokens -------------------------------------------------------------------------

@pytest.mark.parametrize("method,path", [
    ("post", "/api/issuer/credentials"),
    ("get", "/api/issuer/credentials"),
    ("post", "/api/issuer/credentials/0x" + "11" * 32 + "/revoke"),
])
@pytest.mark.parametrize("headers", [{}, {"X-Issuer-Token": "wrong"}, {"X-Issuer-Token": ADMIN_TOKEN}])
def test_issuer_endpoints_reject_missing_or_wrong_token(client, method, path, headers):
    r = getattr(client, method)(path, json={}, headers=headers)
    assert r.status_code == 401
    assert r.get_json()["error"] == "UNAUTHORIZED"


@pytest.mark.parametrize("method,path", [
    ("post", "/api/admin/issuers"),
    ("get", "/api/admin/issuers"),
    ("post", "/api/admin/issuers/0x0000000000000000000000000000000000000001/deactivate"),
])
@pytest.mark.parametrize("headers", [{}, {"X-Admin-Token": "wrong"}, {"X-Admin-Token": ISSUER_TOKEN}])
def test_admin_endpoints_reject_missing_or_wrong_token(client, method, path, headers):
    r = getattr(client, method)(path, json={}, headers=headers)
    assert r.status_code == 401


def test_issue_rejects_bad_input(client):
    bad = [
        {"holder_did": "not-a-did"},
        {"student_id": "lowercase-not-allowed"},
        {"enrollment_status": "maybe"},
        {"valid_days": 0},
        {"label": ""},
    ]
    for override in bad:
        body = {"holder_did": Holder().did, "label": "x", "student_id": "DEMO-1", "programme": "BSc", "enrollment_status": "enrolled"}
        body.update(override)
        r = client.post("/api/issuer/credentials", json=body, headers={"X-Issuer-Token": ISSUER_TOKEN})
        assert r.status_code == 400, override


# ----- web security headers ----------------------------------------------------------

@pytest.mark.parametrize("path", ["/", "/wallet", "/api/health"])
def test_security_headers(client, path):
    r = client.get(path)
    csp = r.headers.get("Content-Security-Policy", "")
    assert "script-src 'self'" in csp and "unsafe-inline" not in csp
    assert "object-src 'none'" in csp
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"


def test_pages_have_no_inline_scripts_or_cdn(client):
    for path in ["/", "/admin", "/issuer", "/wallet"]:
        html = client.get(path).get_data(as_text=True)
        assert "<script>" not in html
        assert "http://" not in html and "https://" not in html, path
