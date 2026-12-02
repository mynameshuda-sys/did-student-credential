# Data model

**In plain language:** this file defines the exact shapes of the data: the credential the university signs, the presentation the wallet sends, the database tables, the smart contract's functions, the web API, and every reason a verification can fail.

All examples use synthetic data. Addresses below are illustrative placeholders.

## 1. Credential (Verifiable Credential–shaped JSON)

```json
{
  "@context": ["https://www.w3.org/ns/credentials/v2"],
  "id": "urn:uuid:3f6c2a5e-8d1b-4c7a-9e2f-5b8a1d0c4e77",
  "type": ["VerifiableCredential", "StudentCredential"],
  "issuer": "did:ethr:0x7a69:0x1111111111111111111111111111111111111111",
  "validFrom": "2026-12-02T10:00:00Z",
  "validUntil": "2027-12-02T10:00:00Z",
  "credentialSubject": {
    "id": "did:ethr:0x7a69:0x2222222222222222222222222222222222222222",
    "studentId": "DEMO-0001",
    "institution": "Demo University",
    "programme": "BSc Computer Science",
    "enrollmentStatus": "enrolled"
  },
  "proof": {
    "type": "EthereumEip191Signature",
    "created": "2026-12-02T10:00:00Z",
    "verificationMethod": "did:ethr:0x7a69:0x1111111111111111111111111111111111111111#controller",
    "proofPurpose": "assertionMethod",
    "canonicalization": "RFC8785-JCS",
    "credentialHash": "0x<64 hex>",
    "proofValue": "0x<130 hex: r || s || v>"
  }
}
```

Rules:
- `id` is `urn:uuid:` + a random v4 UUID (122 random bits, from Python `uuid.uuid4`). It makes every credential hash unguessable. A student ID alone is never hashed.
- **Credential hash** = `keccak256( JCS( credential without "proof" ) )`, as a `bytes32`.
- **Signature** = EIP-191 personal-sign (version `0x45`) over the 32 hash bytes with the issuer key (`eth_account.messages.encode_defunct(primitive=hash)` + `Account.sign_message`).
- **Verification** recovers the signer from the hash and `proofValue` and compares it with the address in `issuer`. `proof.credentialHash` is for display only; the verifier always recomputes the hash.
- DIDs must match `did:ethr:0x7a69:0x` + 40 hex characters (`0x7a69` = 31337).
- Allowed `enrollmentStatus` values: `enrolled`, `graduated`, `suspended`, `withdrawn`.

## 2. Presentation

```json
{
  "type": "StudentPresentation",
  "holder": "did:ethr:0x7a69:0x2222222222222222222222222222222222222222",
  "requestId": "req_8Jx1Qf3mZ0bV2t5Y",
  "nonce": "0x<64 hex>",
  "verifiableCredential": { "...": "the credential exactly as claimed" },
  "holderProof": {
    "type": "EthereumEip191Signature",
    "payloadHash": "0x<64 hex>",
    "signature": "0x<130 hex>"
  }
}
```

**Holder proof payload** (signed by the wallet with the holder key):

```json
{"credentialHash":"0x…","holder":"did:ethr:0x7a69:0x…","nonce":"0x…","requestId":"req_…","type":"HolderProof"}
```

- `payloadHash = keccak256( JCS(payload) )`, and the wallet signs it with EIP-191 (`ethers.Wallet.signMessage(getBytes(payloadHash))`).
- The payload is a flat object whose values are ASCII strings. For such an object, RFC 8785 output is exactly `JSON.stringify` with keys sorted. The browser builds it that way, and the backend builds it with the `jcs` library; a test checks the two agree.
- The verifier rebuilds the payload from the **recomputed** credential hash and the **stored** request nonce. It never trusts `payloadHash` from the client.

## 3. SQLite tables

```sql
CREATE TABLE offers (
  claim_code_hash TEXT PRIMARY KEY,      -- sha256 of the claim code; the code itself is not stored
  credential_json TEXT NOT NULL,         -- deleted when claimed
  credential_hash TEXT NOT NULL,
  created_at      INTEGER NOT NULL,      -- unix seconds
  expires_at      INTEGER NOT NULL       -- created_at + 900
);

CREATE TABLE issued_index (
  credential_hash TEXT PRIMARY KEY,
  label           TEXT NOT NULL,         -- issuer's own note, e.g. "Demo cohort A" (no personal data)
  holder_did      TEXT NOT NULL,
  tx_hash         TEXT NOT NULL,
  issued_at       INTEGER NOT NULL,
  status          TEXT NOT NULL DEFAULT 'Active',   -- Active | Revoked (mirror; chain is the truth)
  revoke_tx_hash  TEXT,
  revoked_at      INTEGER
);

CREATE TABLE verifier_requests (
  id               TEXT PRIMARY KEY,     -- "req_" + random
  verifier_name    TEXT NOT NULL,
  requested_claims TEXT NOT NULL,        -- JSON array
  nonce            TEXT NOT NULL,        -- 0x + 64 hex, from secrets.token_bytes(32)
  created_at       INTEGER NOT NULL,
  expires_at       INTEGER NOT NULL,     -- created_at + 300
  used_at          INTEGER
);

CREATE TABLE audit_log (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  ts          INTEGER NOT NULL,
  event       TEXT NOT NULL,             -- e.g. ISSUE, REVOKE, CLAIM, VERIFY, CHECK
  hash_prefix TEXT,                      -- first 10 characters of the credential hash, or NULL
  result      TEXT NOT NULL,             -- OK / GRANTED / DENIED / FAILED
  reason_code TEXT
);
```

## 4. Smart contract interface (`IdentityRegistry.sol`)

```solidity
enum Status { None, Active, Revoked }

// Issuers (owner only)
function registerIssuer(address issuer, string calldata name) external onlyOwner;
function deactivateIssuer(address issuer) external onlyOwner;
function isTrustedIssuer(address issuer) external view returns (bool);
function getIssuer(address issuer) external view returns (bool registered, bool active, uint64 registeredAt);

// Credentials
function issueCredential(bytes32 credentialHash) external;          // caller must be a trusted issuer
function revokeCredential(bytes32 credentialHash) external;         // anchoring issuer or owner
function getCredentialStatus(bytes32 credentialHash) external view
    returns (Status status, address issuer, uint64 issuedAt, uint64 revokedAt);

// Events
event IssuerRegistered(address indexed issuer, string name);
event IssuerDeactivated(address indexed issuer);
event CredentialIssued(bytes32 indexed credentialHash, address indexed issuer);
event CredentialRevoked(bytes32 indexed credentialHash, address indexed issuer, address indexed revokedBy);

// Custom errors
error ZeroAddress();
error EmptyName();
error NameTooLong();                         // > 64 bytes
error IssuerAlreadyRegistered(address issuer);
error IssuerNotActive(address issuer);       // deactivate an unknown or already inactive issuer
error NotTrustedIssuer(address caller);
error ZeroHash();
error CredentialAlreadyExists(bytes32 credentialHash);
error CredentialNotActive(bytes32 credentialHash);   // revoke unknown or already revoked
error NotCredentialIssuer(address caller, bytes32 credentialHash);
// plus OpenZeppelin's OwnableUnauthorizedAccount(address) for onlyOwner
```

Design notes:
- The organisation name is emitted in `IssuerRegistered` and **not** returned by any view function. That keeps the ABI privacy rule simple: only `registerIssuer` takes a string, and no function returns one. The backend reads names from the events.
- A deactivated issuer cannot issue, but can still revoke credentials it anchored earlier.
- An issuer cannot be registered twice, even after deactivation.

## 5. REST API

All JSON. Errors: `{"error": "<CODE>", "message": "<plain text>"}` with no stack traces. Request bodies over 64 KB are rejected (413 / `MALFORMED`).

| Method | Path | Caller | Auth header | Request | Response | Errors |
| --- | --- | --- | --- | --- | --- | --- |
| GET | `/api/health` | anyone | — | — | `{ok, chain_id, contract}` | 503 `CHAIN_UNAVAILABLE` |
| GET | `/api/admin/issuers` | Admin page | `X-Admin-Token` | — | `{issuers:[{address, name, active, registered_at}]}` | 401 `UNAUTHORIZED`, 503 |
| POST | `/api/admin/issuers` | Admin page | `X-Admin-Token` | `{address, name}` | `{address, name, tx_hash}` | 400 `INVALID_INPUT`, 401, 409 `ALREADY_REGISTERED`, 503 |
| POST | `/api/admin/issuers/<address>/deactivate` | Admin page | `X-Admin-Token` | — | `{address, tx_hash}` | 400, 401, 409 `NOT_ACTIVE`, 503 |
| GET | `/api/issuer/credentials` | Issuer page | `X-Issuer-Token` | — | `{credentials:[{credential_hash, label, holder_did, tx_hash, issued_at, status, revoke_tx_hash}]}` | 401 |
| POST | `/api/issuer/credentials` | Issuer page | `X-Issuer-Token` | `{holder_did, label, student_id, programme, enrollment_status, valid_days?}` | `{claim_code, credential_hash, tx_hash, expires_at}` | 400 `INVALID_INPUT`, 401, 403 `ISSUER_NOT_TRUSTED`, 503 |
| POST | `/api/issuer/credentials/<hash>/revoke` | Issuer page | `X-Issuer-Token` | — | `{credential_hash, tx_hash}` | 400, 401, 409 `NOT_ACTIVE`, 503 |
| POST | `/api/wallet/claim` | Wallet page | — | `{claim_code}` | `{credential}` | 400, 404 `OFFER_NOT_FOUND`, 410 `OFFER_EXPIRED` |
| POST | `/api/verifier/requests` | Verifier page | — | `{verifier_name, requested_claims[]}` | `{request_id, nonce, expires_at, requested_claims, verifier_name}` | 400 `INVALID_INPUT` |
| GET | `/api/verifier/requests/<id>` | Wallet page | — | — | `{request_id, verifier_name, requested_claims, nonce, expires_at, status}` | 404 `REQUEST_UNKNOWN` |
| GET | `/api/verifier/requests/<id>/result` | Verifier page | — | — | latest result for that request or `{status:"pending"}` | 404 |
| POST | `/api/verifier/presentations` | Wallet page | — | presentation JSON | `{access, reason_code, message, checks[], disclosed}` | always 200 with a decision (denied on any error) |
| POST | `/api/verifier/check-credential` | Verifier page | — | credential JSON | `{credential_valid, reason_code, message, checks[], note}` | always 200 |
| GET | `/api/activity` | Activity page | — | — | `{events:[{event, block, tx_hash, issuer, credential_hash, name?}]}` | 503 |

Requestable claims: `studentId`, `institution`, `programme`, `enrollmentStatus`.

## 6. Verification reason codes

Checks run in this order and stop at the first failure.

| Order | Code | Plain-language message |
| --- | --- | --- |
| — | `OK` | All checks passed. Access granted. |
| 1 | `MALFORMED` | The submission is not valid JSON or is too large. |
| 2 | `MISSING_CREDENTIAL` | No credential was included in the presentation. |
| 2 | `SCHEMA_INVALID` | The credential or presentation is missing required fields or has fields in the wrong format. |
| 3 | `NOT_YET_VALID` | This credential is not valid yet; its start date is in the future. |
| 3 | `EXPIRED` | This credential has expired. |
| 4 | `BAD_SIGNATURE` | The issuer's signature does not match the credential. It may have been changed after it was signed. |
| 5 | `UNTRUSTED_ISSUER` | The organisation that signed this credential is not on the trusted issuer list. |
| 6 | `NOT_ANCHORED` | This credential was never recorded on the blockchain by its issuer. |
| 6 | `REVOKED` | The issuer has revoked this credential. |
| 7 | `REQUEST_UNKNOWN` | This verification request does not exist. |
| 7 | `REQUEST_EXPIRED` | This verification request has expired. Please start a new one. |
| 7 | `REQUEST_REPLAYED` | This verification request has already been used. A presentation can only be used once. |
| 7 | `HOLDER_MISMATCH` | The person presenting this credential is not the person it was issued to. |
| 7 | `HOLDER_PROOF_INVALID` | The holder's proof is missing or invalid. |
| any | `CHAIN_UNAVAILABLE` | The blockchain could not be reached, so access is denied for safety. |
| any | `INTERNAL_ERROR` | Something went wrong while checking, so access is denied for safety. |

The credential-only check (`/api/verifier/check-credential`) runs orders 1–6 and never returns "access granted".
