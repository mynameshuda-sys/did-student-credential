"""Verification core: ordered checks, first failure wins, fail closed.

Order (docs/data-model.md section 6):
  1 format  2 schema  3 validity window  4 issuer signature
  5 issuer trusted on-chain  6 anchored + Active on-chain (same issuer)
  7 request (unknown / replayed / expired) + holder proof   [presentations only]
Any chain error -> CHAIN_UNAVAILABLE. Any other unexpected error -> INTERNAL_ERROR.
Access is granted only when every check has passed.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from web3 import Web3

from . import credentials as vc
from .chain import Chain, ChainUnavailable

MESSAGES = {
    "OK": "All checks passed. Access granted.",
    "MALFORMED": "The submission is not valid JSON or is too large.",
    "MISSING_CREDENTIAL": "No credential was included in the presentation.",
    "SCHEMA_INVALID": "The credential or presentation is missing required fields or has fields in the wrong format.",
    "EXPIRED": "This credential has expired.",
    "NOT_YET_VALID": "This credential is not valid yet; its start date is in the future.",
    "BAD_SIGNATURE": "The issuer's signature does not match the credential. It may have been changed after it was signed.",
    "UNTRUSTED_ISSUER": "The organisation that signed this credential is not on the trusted issuer list.",
    "NOT_ANCHORED": "This credential was never recorded on the blockchain by its issuer.",
    "REVOKED": "The issuer has revoked this credential.",
    "HOLDER_MISMATCH": "The person presenting this credential is not the person it was issued to.",
    "HOLDER_PROOF_INVALID": "The holder's proof is missing or invalid.",
    "REQUEST_UNKNOWN": "This verification request does not exist.",
    "REQUEST_EXPIRED": "This verification request has expired. Please start a new one.",
    "REQUEST_REPLAYED": "This verification request has already been used. A presentation can only be used once.",
    "CHAIN_UNAVAILABLE": "The blockchain could not be reached, so access is denied for safety.",
    "INTERNAL_ERROR": "Something went wrong while checking, so access is denied for safety.",
}

CHECKS = [
    ("format", "Format (valid JSON)"),
    ("schema", "Required fields present"),
    ("validity", "Within validity dates"),
    ("signature", "Issuer signature genuine"),
    ("issuer_trusted", "Issuer trusted on-chain"),
    ("status", "Credential active on-chain"),
    ("holder", "Holder proof and one-time request"),
]
CREDENTIAL_ONLY_CHECKS = CHECKS[:6]
REQUESTABLE_CLAIMS = vc.SUBJECT_CLAIMS
REQUEST_ID_RE = re.compile(r"^req_[A-Za-z0-9_-]{8,40}$")
NONCE_RE = re.compile(r"^0x[0-9a-f]{64}$")
CHECK_ONLY_NOTE = "Credential check only — access needs a full presentation with holder proof."


class Fail(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


class Outcome:
    """Collects per-check results and the final decision."""

    def __init__(self, checks):
        self.checks = [{"id": cid, "label": label, "status": "skipped"} for cid, label in checks]
        self.credential_hash: str | None = None
        self.credential: dict | None = None
        self.reason_code = "OK"
        self.detail = ""

    def passed(self, check_id: str, detail: str = "") -> None:
        for c in self.checks:
            if c["id"] == check_id:
                c["status"] = "pass"
                if detail:
                    c["detail"] = detail

    def failed(self, check_id: str, code: str, detail: str = "") -> None:
        self.reason_code = code
        self.detail = detail
        for c in self.checks:
            if c["id"] == check_id:
                c["status"] = "fail"
                c["detail"] = code


# ----- individual steps -------------------------------------------------------------

def _require_str(obj: dict, key: str, max_len: int = 200) -> str:
    v = obj.get(key)
    if not isinstance(v, str) or not v or len(v) > max_len:
        raise Fail("SCHEMA_INVALID", f"{key} missing or invalid")
    return v


def check_credential_schema(cred) -> None:
    if not isinstance(cred, dict):
        raise Fail("SCHEMA_INVALID", "credential is not an object")
    ctx = cred.get("@context")
    if not isinstance(ctx, list) or not ctx or ctx[0] != vc.VC_CONTEXT:
        raise Fail("SCHEMA_INVALID", "@context")
    if not isinstance(cred.get("id"), str) or not vc.UUID_URN_RE.match(cred["id"]):
        raise Fail("SCHEMA_INVALID", "id")
    types = cred.get("type")
    if not isinstance(types, list) or not all(t in types for t in vc.CREDENTIAL_TYPES):
        raise Fail("SCHEMA_INVALID", "type")
    try:
        vc.address_from_did(cred.get("issuer"))
    except ValueError as exc:
        raise Fail("SCHEMA_INVALID", "issuer") from exc
    for key in ("validFrom", "validUntil"):
        try:
            vc.parse_time(_require_str(cred, key, 40))
        except ValueError as exc:
            raise Fail("SCHEMA_INVALID", key) from exc
    subject = cred.get("credentialSubject")
    if not isinstance(subject, dict):
        raise Fail("SCHEMA_INVALID", "credentialSubject")
    try:
        vc.address_from_did(subject.get("id"))
    except ValueError as exc:
        raise Fail("SCHEMA_INVALID", "credentialSubject.id") from exc
    for claim in vc.SUBJECT_CLAIMS:
        _require_str(subject, claim, 120)
    proof = cred.get("proof")
    if not isinstance(proof, dict) or proof.get("type") != vc.PROOF_TYPE:
        raise Fail("SCHEMA_INVALID", "proof")
    if not isinstance(proof.get("proofValue"), str) or not vc.SIG_RE.match(proof["proofValue"]):
        raise Fail("SCHEMA_INVALID", "proof.proofValue")


def check_validity(cred: dict, now: datetime) -> None:
    if now < vc.parse_time(cred["validFrom"]):
        raise Fail("NOT_YET_VALID")
    if now > vc.parse_time(cred["validUntil"]):
        raise Fail("EXPIRED")


def check_signature(cred: dict) -> tuple[str, str]:
    h = vc.credential_hash(cred)
    issuer = vc.address_from_did(cred["issuer"])
    try:
        signer = vc.recover_signer(h, cred["proof"]["proofValue"])
    except Exception as exc:
        raise Fail("BAD_SIGNATURE", "signature could not be parsed") from exc
    if signer != issuer:
        raise Fail("BAD_SIGNATURE")
    return h, issuer


def check_issuer_trusted(chain: Chain, issuer: str) -> None:
    if not chain.is_trusted_issuer(issuer):
        raise Fail("UNTRUSTED_ISSUER")


def check_status(chain: Chain, h: str, issuer: str) -> None:
    status = chain.get_credential_status(h)
    if status.status == "None":
        raise Fail("NOT_ANCHORED")
    if Web3.to_checksum_address(status.issuer) != issuer:
        raise Fail("NOT_ANCHORED", "anchored by a different issuer")
    if status.status == "Revoked":
        raise Fail("REVOKED")
    if status.status != "Active":
        raise Fail("NOT_ANCHORED")


def run_credential_checks(cred, chain: Chain, now: datetime, outcome: Outcome) -> None:
    """Steps 2-6 on a parsed credential. Raises Fail on the first problem."""
    current = "schema"
    try:
        check_credential_schema(cred)
        outcome.credential = cred
        outcome.passed("schema")
        current = "validity"
        check_validity(cred, now)
        outcome.passed("validity")
        current = "signature"
        h, issuer = check_signature(cred)
        outcome.credential_hash = h
        outcome.passed("signature")
        current = "issuer_trusted"
        check_issuer_trusted(chain, issuer)
        outcome.passed("issuer_trusted")
        current = "status"
        check_status(chain, h, issuer)
        outcome.passed("status")
    except Fail as f:
        outcome.failed(current, f.code, f.detail)
        raise
    except ChainUnavailable:
        outcome.failed(current, "CHAIN_UNAVAILABLE")
        raise


# ----- public entry points ------------------------------------------------------------

def _parse(raw: bytes) -> dict:
    if raw is None or len(raw) > 64 * 1024:
        raise Fail("MALFORMED", "too large")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise Fail("MALFORMED", "not JSON") from exc
    if not isinstance(data, dict):
        raise Fail("MALFORMED", "not a JSON object")
    return data


def _finish(outcome: Outcome) -> dict:
    return {
        "reason_code": outcome.reason_code,
        "message": MESSAGES[outcome.reason_code],
        "checks": outcome.checks,
    }


def check_credential_only(raw: bytes, chain: Chain, now: datetime | None = None) -> tuple[dict, str | None]:
    """Steps 1-6 on a bare credential. Never grants access. Returns (result, credential_hash)."""
    now = now or datetime.now(timezone.utc)
    outcome = Outcome(CREDENTIAL_ONLY_CHECKS)
    try:
        try:
            cred = _parse(raw)
        except Fail as f:
            outcome.failed("format", f.code, f.detail)
            raise
        outcome.passed("format")
        run_credential_checks(cred, chain, now, outcome)
    except Fail:
        pass
    except ChainUnavailable:
        outcome.reason_code = "CHAIN_UNAVAILABLE"  # the failing check was marked in run_credential_checks
    except Exception:
        outcome.reason_code = "INTERNAL_ERROR"
    result = _finish(outcome)
    result["credential_valid"] = outcome.reason_code == "OK"
    result["note"] = CHECK_ONLY_NOTE
    if result["credential_valid"]:
        result["message"] = "The credential is genuine, from a trusted issuer and active on-chain. " + CHECK_ONLY_NOTE
    return result, outcome.credential_hash


def verify_presentation(raw: bytes, chain: Chain, requests_store, now: datetime | None = None) -> tuple[dict, str | None, str | None]:
    """Full verification. Returns (result, credential_hash, request_id).

    `requests_store` provides get(request_id) -> row|None and mark_used(request_id) -> bool.
    """
    now = now or datetime.now(timezone.utc)
    outcome = Outcome(CHECKS)
    request_id = None
    disclosed: dict = {}
    try:
        try:
            pres = _parse(raw)
        except Fail as f:
            outcome.failed("format", f.code, f.detail)
            raise
        outcome.passed("format")

        # Presentation envelope
        try:
            if pres.get("verifiableCredential") in (None, {}, [], ""):
                raise Fail("MISSING_CREDENTIAL")
            if pres.get("type") != "StudentPresentation":
                raise Fail("SCHEMA_INVALID", "type")
            rid = pres.get("requestId")
            if not isinstance(rid, str) or not REQUEST_ID_RE.match(rid):
                raise Fail("SCHEMA_INVALID", "requestId")
            request_id = rid
            if not isinstance(pres.get("nonce"), str) or not NONCE_RE.match(pres["nonce"]):
                raise Fail("SCHEMA_INVALID", "nonce")
            try:
                vc.address_from_did(pres.get("holder"))
            except ValueError as exc:
                raise Fail("SCHEMA_INVALID", "holder") from exc
        except Fail as f:
            outcome.failed("schema", f.code, f.detail)
            raise

        cred = pres["verifiableCredential"]
        run_credential_checks(cred, chain, now, outcome)

        # Step 7: request + holder proof
        try:
            req = requests_store.get(request_id)
            if req is None:
                raise Fail("REQUEST_UNKNOWN")
            if req["used_at"] is not None:
                raise Fail("REQUEST_REPLAYED")
            if req["expires_at"] < int(now.timestamp()):
                raise Fail("REQUEST_EXPIRED")
            if pres["nonce"] != req["nonce"]:
                raise Fail("HOLDER_PROOF_INVALID", "nonce does not match the request")
            subject_did = cred["credentialSubject"]["id"]
            if pres["holder"] != subject_did:
                raise Fail("HOLDER_MISMATCH", "holder DID differs from credentialSubject.id")
            proof = pres.get("holderProof")
            if not isinstance(proof, dict) or not isinstance(proof.get("signature"), str) or not vc.SIG_RE.match(proof["signature"]):
                raise Fail("HOLDER_PROOF_INVALID", "missing holder proof")
            # Rebuild what the holder must have signed from trusted values only.
            payload = vc.holder_payload(outcome.credential_hash, subject_did, req["nonce"], request_id)
            try:
                signer = vc.recover_signer(vc.holder_payload_hash(payload), proof["signature"])
            except Exception as exc:
                raise Fail("HOLDER_PROOF_INVALID", "signature could not be parsed") from exc
            if signer != vc.address_from_did(subject_did):
                raise Fail("HOLDER_MISMATCH", "signed by a different key")
            if not requests_store.mark_used(request_id, int(now.timestamp())):
                raise Fail("REQUEST_REPLAYED")
            outcome.passed("holder")
            disclosed = {c: cred["credentialSubject"][c] for c in req["requested_claims"]}
        except Fail as f:
            outcome.failed("holder", f.code, f.detail)
            raise
    except Fail:
        pass
    except ChainUnavailable:
        outcome.reason_code = "CHAIN_UNAVAILABLE"  # the failing check was marked in run_credential_checks
    except Exception:
        outcome.reason_code = "INTERNAL_ERROR"

    granted = outcome.reason_code == "OK" and all(c["status"] == "pass" for c in outcome.checks)
    if not granted and outcome.reason_code == "OK":  # defensive: never grant on an incomplete run
        outcome.reason_code = "INTERNAL_ERROR"
    result = _finish(outcome)
    result["access"] = "granted" if granted else "denied"
    result["disclosed"] = disclosed if granted else {}
    return result, outcome.credential_hash, request_id
