# Architecture

**In plain language:** four browser pages talk to one Flask server on your own PC. The server keeps short-lived working data in a small SQLite file and talks to a local test blockchain. On the blockchain, one smart contract keeps the list of trusted universities and the status of each credential's fingerprint (hash). The student's key and credentials never leave the browser wallet. The university's key never leaves the server.

## (a) System architecture

```mermaid
flowchart LR
  subgraph Browser["Browser (127.0.0.1:5000)"]
    A[Admin page]
    I[Issuer page]
    W["Wallet page<br/>holder key + credentials<br/>in localStorage"]
    V[Verifier page]
    ACT[Activity page]
  end
  subgraph Backend["Flask backend (127.0.0.1 only)"]
    API["REST API<br/>admin / issuer / wallet / verifier / activity"]
    CRED["credentials.py<br/>JCS + keccak + EIP-191"]
    VER["verification.py<br/>ordered checks, fail closed"]
    CH["chain.py<br/>web3.py, locked tx sender"]
    ENV[("backend/.env<br/>admin + issuer keys, tokens")]
  end
  DB[("SQLite<br/>offers, issued_index,<br/>verifier_requests, audit_log")]
  subgraph Chain["Hardhat node (127.0.0.1:8545, chain 31337)"]
    C["IdentityRegistry.sol<br/>trusted issuers + credential status"]
  end
  A & I & W & V & ACT -->|local HTTP, JSON| API
  API --> CRED & VER
  VER --> CH
  API --> CH
  API --> DB
  ENV -.read at startup.-> API
  CH -->|JSON-RPC| C
```

## (b) Use cases

```mermaid
flowchart LR
  Admin((Admin))
  Issuer((Issuer<br/>Demo University))
  Holder((Holder<br/>student wallet))
  Verifier((Verifier<br/>Demo Library))

  UC1[Register trusted issuer]
  UC2[Deactivate issuer]
  UC3[List issuers]
  UC4[Issue + anchor credential]
  UC5[Revoke credential]
  UC6[List issued credentials]
  UC7[Create identity key + DID]
  UC8[Claim credential with code]
  UC9[View credentials]
  UC10[Consent + present credential]
  UC11[Create request with nonce]
  UC12[Verify presentation]
  UC13[Check bare credential]
  UC14[View on-chain activity]

  Admin --> UC1 & UC2 & UC3
  Issuer --> UC4 & UC5 & UC6
  Holder --> UC7 & UC8 & UC9 & UC10
  Verifier --> UC11 & UC12 & UC13
  Admin & Issuer & Verifier --> UC14
```

## (c) Sequence: the 8-step flow, with failure branches

```mermaid
sequenceDiagram
  autonumber
  actor Admin
  actor Student as Holder (wallet)
  participant Flask as Flask backend
  participant DB as SQLite
  participant SC as IdentityRegistry (chain)
  actor Lib as Verifier (Demo Library)

  Admin->>Flask: POST /api/admin/issuers (X-Admin-Token)
  Flask->>SC: registerIssuer(issuer, "Demo University") [owner key]
  SC-->>Flask: IssuerRegistered event
  Student->>Student: create key + DID did:ethr:0x7a69:<address>
  Student-->>Flask: (gives DID to the university out of band)
  Flask->>Flask: build VC, JCS canonicalize, keccak-256, EIP-191 sign [issuer key]
  Flask->>SC: issueCredential(hash) [issuer key]
  SC-->>Flask: CredentialIssued(hash, issuer)
  Flask->>DB: store index row + one-time offer (claim code, 15 min)
  Student->>Flask: POST /api/wallet/claim {claim_code}
  alt code unknown / used / expired
    Flask-->>Student: 404 OFFER_NOT_FOUND / 410 OFFER_EXPIRED
  else valid
    Flask->>DB: delete offer (server copy gone)
    Flask-->>Student: credential JSON (stored in localStorage)
  end
  Lib->>Flask: POST /api/verifier/requests {claims}
  Flask->>DB: store request + random nonce (5 min)
  Flask-->>Lib: request id
  Lib-->>Student: request id (shown on screen)
  Student->>Flask: GET /api/verifier/requests/{id}
  Student->>Student: consent screen lists the claims; student clicks Share
  Student->>Student: sign holder proof (request id, nonce, credential hash) [holder key]
  Student->>Flask: POST /api/verifier/presentations
  Flask->>Flask: 1 format → 2 schema → 3 validity dates → 4 issuer signature
  alt any of 1–4 fails
    Flask-->>Lib: DENIED: MALFORMED / MISSING_CREDENTIAL / SCHEMA_INVALID / EXPIRED / NOT_YET_VALID / BAD_SIGNATURE
  end
  Flask->>SC: isTrustedIssuer(issuer), getCredentialStatus(hash)
  alt chain error
    Flask-->>Lib: DENIED: CHAIN_UNAVAILABLE (fail closed)
  else issuer not trusted
    Flask-->>Lib: DENIED: UNTRUSTED_ISSUER
  else status None / Revoked
    Flask-->>Lib: DENIED: NOT_ANCHORED / REVOKED
  end
  Flask->>DB: load request; check unknown / expired / used
  alt request problem
    Flask-->>Lib: DENIED: REQUEST_UNKNOWN / REQUEST_EXPIRED / REQUEST_REPLAYED
  else holder proof does not match
    Flask-->>Lib: DENIED: HOLDER_MISMATCH / HOLDER_PROOF_INVALID
  else all checks pass
    Flask->>DB: mark request used; audit (result, code, hash prefix)
    Flask-->>Lib: GRANTED + only the requested claims
  end
```

## (d) Data flow, trust boundaries, on-chain vs off-chain

```mermaid
flowchart TB
  subgraph TB1["Trust boundary 1: student's browser"]
    HK["Holder private key"]
    WC["Stored credentials"]
  end
  subgraph TB2["Trust boundary 2: backend (university + library services)"]
    IK["Issuer + admin private keys<br/>(backend/.env)"]
    OFF[("SQLite: offers (deleted on claim),<br/>issued_index (hash, label, holder DID, tx hash),<br/>verifier_requests (nonce), audit_log (hash prefix only)")]
  end
  subgraph TB3["Trust boundary 3: blockchain (PUBLIC)"]
    ON["Issuer address, active flag, org name<br/>Credential hash, status, issuer, timestamps<br/>Events: IssuerRegistered/Deactivated, CredentialIssued/Revoked"]
  end
  IK -- "signed tx: hash only" --> ON
  OFF -- "credential (once, on claim)" --> WC
  HK -- "presentation: credential + holder proof" --> TB2
  TB2 -- "read status / trust" --> ON
  TB2 -- "only requested claims" --> VR["Verifier screen"]
```

| Data | Where | Public? |
| --- | --- | --- |
| Issuer address, active flag, organisation name (event only) | On-chain | Yes |
| Credential hash, status, issuing issuer, issued/revoked timestamps | On-chain | Yes |
| Full credential (student ID, programme, enrolment status, holder DID) | Wallet localStorage; server only until claimed | No |
| Issuer and admin private keys | `backend/.env` | No |
| Holder private key | Wallet localStorage | No |
| Claim codes, verifier nonces | SQLite (short-lived) | No |
| Audit log: time, event, result, reason code, 10-char hash prefix | SQLite | No (and contains no personal data) |

## Threats and mitigations

| Threat | What an attacker tries | Mitigation in the prototype | Residual risk |
| --- | --- | --- | --- |
| Forged credential | Writes a credential claiming to be from Demo University | Signature must recover the issuer address in the credential **and** that address must be a trusted issuer on-chain → `BAD_SIGNATURE` or `UNTRUSTED_ISSUER` | None if the issuer key is safe |
| Modified credential | Edits a claim (e.g. enrolment status) after signing | Hash of the canonical JSON changes, so the recovered signer differs → `BAD_SIGNATURE` | — |
| Untrusted issuer | Signs credentials with their own key | Registry lookup → `UNTRUSTED_ISSUER`; only the owner can add issuers | Governance of who is trusted is outside the system |
| Revoked credential | Keeps using a credential after revocation | On-chain status check each time → `REVOKED` | Depends on the chain being reachable (fail closed otherwise) |
| Replayed presentation | Resubmits a captured presentation | One-time nonce, 5-minute expiry, request marked used → `REQUEST_REPLAYED` / `REQUEST_EXPIRED` | — |
| Copied credential used by someone else | Copies the credential file and presents it | Holder proof must be signed by the key matching `credentialSubject.id` → `HOLDER_MISMATCH` | A stolen holder **key** defeats this |
| Leaked issuer key | Steals Demo University's key and issues fakes | Key only in `backend/.env`, never in frontend/git; owner can deactivate the issuer → `UNTRUSTED_ISSUER` for all its credentials | Credentials verified before deactivation were accepted; no key rotation in the prototype |
| PII leaking on-chain | Reads chain data to learn about students | Only hashes of credentials containing a random 128-bit `id` go on-chain; ABI privacy test; PII scan | Hashes and timing can still be correlated |
| Chain outage | Chain down during verification | Every chain error → denied with `CHAIN_UNAVAILABLE` (fail closed) | Availability depends on the node |
