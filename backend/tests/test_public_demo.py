"""Public demo mode (hosted link): no tokens for issuing, admin writes disabled,
per-browser isolation of issued credentials, rate limits, and the same verification."""
from __future__ import annotations

import pytest

from backend.app import common, create_app

from .conftest import Holder, claim_via_api
from .test_verification import new_request, present

SESSION_A = {"X-Demo-Session": "a" * 32}
SESSION_B = {"X-Demo-Session": "b" * 32}


@pytest.fixture
def public_client(chain_env, tmp_path):
    common._rate_hits.clear()
    app = create_app(chain_env.config(tmp_path, PUBLIC_DEMO=True))
    yield app.test_client()
    common._rate_hits.clear()


def issue(client, holder_did, headers):
    return client.post("/api/issuer/credentials", headers=headers, json={
        "holder_did": holder_did, "label": "Public demo", "student_id": "DEMO-0001",
        "programme": "BSc Computer Science", "enrollment_status": "enrolled",
    })


def test_health_reports_public_mode(public_client):
    assert public_client.get("/api/health").get_json()["public_demo"] is True


def test_admin_writes_are_disabled_but_list_is_open(public_client, chain_env):
    r = public_client.post("/api/admin/issuers", json={"address": "0x" + "11" * 20, "name": "Fake University"})
    assert r.status_code == 403 and r.get_json()["error"] == "DISABLED_IN_PUBLIC_DEMO"
    r = public_client.post("/api/admin/issuers/0x" + "11" * 20 + "/deactivate")
    assert r.status_code == 403
    listing = public_client.get("/api/admin/issuers")
    assert listing.status_code == 200
    assert any(i["name"] == "Demo University" for i in listing.get_json()["issuers"])


def test_issuing_needs_a_browser_session_not_a_token(public_client):
    holder = Holder()
    assert issue(public_client, holder.did, {}).status_code == 400
    r = issue(public_client, holder.did, SESSION_A)
    assert r.status_code == 200, r.get_json()


def test_full_flow_works_without_tokens(public_client):
    holder = Holder()
    code = issue(public_client, holder.did, SESSION_A).get_json()["claim_code"]
    cred = claim_via_api(public_client, code)
    result = present(public_client, holder.present(cred, new_request(public_client)))
    assert result["access"] == "granted"


def test_each_browser_sees_and_revokes_only_its_own_credentials(public_client):
    h = issue(public_client, Holder().did, SESSION_A).get_json()["credential_hash"]
    mine = public_client.get("/api/issuer/credentials", headers=SESSION_A).get_json()["credentials"]
    theirs = public_client.get("/api/issuer/credentials", headers=SESSION_B).get_json()["credentials"]
    assert [c["credential_hash"] for c in mine] == [h]
    assert theirs == []
    r = public_client.post(f"/api/issuer/credentials/{h}/revoke", headers=SESSION_B)
    assert r.status_code == 403 and r.get_json()["error"] == "NOT_YOUR_CREDENTIAL"
    assert public_client.post(f"/api/issuer/credentials/{h}/revoke", headers=SESSION_A).status_code == 200


def test_rate_limit_on_issuing(public_client):
    holder = Holder()
    codes = [issue(public_client, holder.did, SESSION_A).status_code for _ in range(11)]
    assert codes[:10] == [200] * 10
    assert codes[10] == 429


def test_private_mode_is_unchanged(client):
    """Without PUBLIC_DEMO the tokens are still required and the session header is ignored."""
    r = client.post("/api/issuer/credentials", headers=SESSION_A, json={})
    assert r.status_code == 401
    assert client.get("/api/health").get_json()["public_demo"] is False
