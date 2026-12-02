"""Credential building, hashing, signing and signer recovery.

Recipe (see docs/data-model.md):
  hash      = keccak256( RFC 8785 JCS( credential without "proof" ) )
  signature = EIP-191 personal-sign of the 32 hash bytes with the issuer key
Only established libraries are used: jcs, eth-account, web3 (keccak). No custom crypto.
"""
from __future__ import annotations

import copy
import re
import uuid
from datetime import datetime, timedelta, timezone

import jcs
from eth_account import Account
from eth_account.messages import encode_defunct
from web3 import Web3

CHAIN_ID_HEX = "0x7a69"  # 31337
DID_PREFIX = f"did:ethr:{CHAIN_ID_HEX}:"
DID_RE = re.compile(r"^did:ethr:0x7a69:(0x[0-9a-fA-F]{40})$")
HASH_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")
SIG_RE = re.compile(r"^0x[0-9a-fA-F]{130}$")
UUID_URN_RE = re.compile(r"^urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

VC_CONTEXT = "https://www.w3.org/ns/credentials/v2"
CREDENTIAL_TYPES = ["VerifiableCredential", "StudentCredential"]
PROOF_TYPE = "EthereumEip191Signature"
ENROLLMENT_STATUSES = ("enrolled", "graduated", "suspended", "withdrawn")
SUBJECT_CLAIMS = ("studentId", "institution", "programme", "enrollmentStatus")


# ----- identifiers ---------------------------------------------------------

def did_for(address: str) -> str:
    return DID_PREFIX + Web3.to_checksum_address(address)


def address_from_did(did: str) -> str:
    """Returns the checksummed address inside a did:ethr:0x7a69 DID, or raises ValueError."""
    if not isinstance(did, str):
        raise ValueError("DID must be a string")
    m = DID_RE.match(did)
    if not m:
        raise ValueError("not a did:ethr:0x7a69:<address> DID")
    return Web3.to_checksum_address(m.group(1))


# ----- time ----------------------------------------------------------------

def format_time(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime(TIME_FORMAT)


def parse_time(value: str) -> datetime:
    return datetime.strptime(value, TIME_FORMAT).replace(tzinfo=timezone.utc)


# ----- building, hashing, signing -----------------------------------------

def build_credential(
    *,
    issuer_address: str,
    holder_did: str,
    student_id: str,
    institution: str,
    programme: str,
    enrollment_status: str,
    valid_from: datetime,
    valid_until: datetime,
) -> dict:
    """Builds the unsigned credential. `id` is a random v4 UUID so the hash cannot be guessed."""
    return {
        "@context": [VC_CONTEXT],
        "id": f"urn:uuid:{uuid.uuid4()}",
        "type": list(CREDENTIAL_TYPES),
        "issuer": did_for(issuer_address),
        "validFrom": format_time(valid_from),
        "validUntil": format_time(valid_until),
        "credentialSubject": {
            "id": holder_did,
            "studentId": student_id,
            "institution": institution,
            "programme": programme,
            "enrollmentStatus": enrollment_status,
        },
    }


def default_validity(valid_days: int, now: datetime | None = None) -> tuple[datetime, datetime]:
    start = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    return start, start + timedelta(days=valid_days)


def canonical_bytes(obj: dict) -> bytes:
    """RFC 8785 canonical JSON bytes."""
    return jcs.canonicalize(obj)


def credential_hash(credential: dict) -> str:
    """keccak256 of the canonical credential with the "proof" property removed, as 0x-hex."""
    unsigned = {k: v for k, v in credential.items() if k != "proof"}
    return Web3.to_hex(Web3.keccak(canonical_bytes(unsigned)))


def sign_hash(hash_hex: str, private_key: str) -> str:
    """EIP-191 personal-sign over the 32 raw hash bytes. Returns 0x-hex signature (65 bytes)."""
    message = encode_defunct(primitive=Web3.to_bytes(hexstr=hash_hex))
    signed = Account.sign_message(message, private_key=private_key)
    return Web3.to_hex(signed.signature)


def recover_signer(hash_hex: str, signature_hex: str) -> str:
    """Recovers the checksummed address that produced `signature_hex` over `hash_hex`."""
    message = encode_defunct(primitive=Web3.to_bytes(hexstr=hash_hex))
    return Account.recover_message(message, signature=signature_hex)


def sign_credential(credential: dict, private_key: str, created: datetime | None = None) -> dict:
    """Returns a copy of the credential with an EIP-191 proof attached."""
    signed = copy.deepcopy({k: v for k, v in credential.items() if k != "proof"})
    h = credential_hash(signed)
    issuer_did = signed["issuer"]
    signed["proof"] = {
        "type": PROOF_TYPE,
        "created": format_time(created or datetime.now(timezone.utc)),
        "verificationMethod": f"{issuer_did}#controller",
        "proofPurpose": "assertionMethod",
        "canonicalization": "RFC8785-JCS",
        "credentialHash": h,
        "proofValue": sign_hash(h, private_key),
    }
    return signed


# ----- holder proof -----------------------------------------------------------

def holder_payload(credential_hash_hex: str, holder_did: str, nonce: str, request_id: str) -> dict:
    """The flat object the wallet signs. All values are ASCII strings (see docs/data-model.md)."""
    return {
        "credentialHash": credential_hash_hex,
        "holder": holder_did,
        "nonce": nonce,
        "requestId": request_id,
        "type": "HolderProof",
    }


def holder_payload_hash(payload: dict) -> str:
    return Web3.to_hex(Web3.keccak(canonical_bytes(payload)))
