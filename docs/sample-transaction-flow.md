# Sample transaction flow (real run)

Captured by `scripts/sample_flow.py` on **2026-12-02 13:52:46 UTC** from the running prototype (chain ID 31337, contract `0x5FbDB2315678afecb367f032d93F642f64180aa3`). Every value below is real output from that run; all personal data is synthetic. API tokens are not shown. Re-run the script to regenerate this file.

Participants in this run: **Demo University** (issuer, `0x70997970C51812dc3A010C7d01b50e0d17dc79C8`), a **student wallet** (`did:ethr:0x7a69:0xdc75626cE2122685EB0Ca20b9d71BC4527B3CCBC`), **Demo Library** (verifier, no key), and the **admin** / contract owner (`0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266`).

## 1. Issuer signs a credential and anchors its hash on-chain

**Input:** `POST /api/issuer/credentials` (header `X-Issuer-Token: <hidden>`)

```json
{
  "holder_did": "did:ethr:0x7a69:0xdc75626cE2122685EB0Ca20b9d71BC4527B3CCBC",
  "label": "Sample flow",
  "student_id": "DEMO-0042",
  "programme": "BSc Computer Science",
  "enrollment_status": "enrolled",
  "valid_days": 365
}
```

**Output:** HTTP 200

```json
{
  "claim_code": "JKCM-BBEG-QZQ3",
  "credential_hash": "0x6d39ddfa0fe21e210eeb6cf80931ddecaeac3340d6d2d3f635ef19e737366b2f",
  "expires_at": 1796220466,
  "tx_hash": "0x6a6cf98357f91683f0f032c69623c154797bf9b3e70acd44246c3dff0458e545"
}
```

**The blockchain transaction** (receipt read back from the node). Only the 32-byte hash is in the input; no student data:

```json
{
  "tx_hash": "0x6a6cf98357f91683f0f032c69623c154797bf9b3e70acd44246c3dff0458e545",
  "block_number": 8,
  "status": "success",
  "from (signer)": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
  "to (contract)": "0x5FbDB2315678afecb367f032d93F642f64180aa3",
  "nonce": 5,
  "gas_used": 50818,
  "decoded_input": {
    "function": "issueCredential",
    "args": {
      "credentialHash": "0x6d39ddfa0fe21e210eeb6cf80931ddecaeac3340d6d2d3f635ef19e737366b2f"
    }
  },
  "raw_input_length_bytes": 36,
  "events": [
    {
      "event": "CredentialIssued",
      "args": {
        "credentialHash": "0x6d39ddfa0fe21e210eeb6cf80931ddecaeac3340d6d2d3f635ef19e737366b2f",
        "issuer": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8"
      }
    }
  ]
}
```

**On-chain status after issuing:** `getCredentialStatus(hash)`

```json
{
  "status": "Active",
  "issuer": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
  "issuedAt": 1796219564,
  "revokedAt": 0
}
```

## 2. The wallet claims the credential with the one-time code

**Input:** `POST /api/wallet/claim`

```json
{
  "claim_code": "JKCM-BBEG-QZQ3"
}
```

**Output:** HTTP 200: the signed credential (kept only in the wallet from now on)

```json
{
  "credential": {
    "@context": [
      "https://www.w3.org/ns/credentials/v2"
    ],
    "credentialSubject": {
      "enrollmentStatus": "enrolled",
      "id": "did:ethr:0x7a69:0xdc75626cE2122685EB0Ca20b9d71BC4527B3CCBC",
      "institution": "Demo University",
      "programme": "BSc Computer Science",
      "studentId": "DEMO-0042"
    },
    "id": "urn:uuid:86309630-0e1f-4580-b7ee-8cd2e91fa568",
    "issuer": "did:ethr:0x7a69:0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
    "proof": {
      "canonicalization": "RFC8785-JCS",
      "created": "2026-12-02T13:52:46Z",
      "credentialHash": "0x6d39ddfa0fe21e210eeb6cf80931ddecaeac3340d6d2d3f635ef19e737366b2f",
      "proofPurpose": "assertionMethod",
      "proofValue": "0x6b62625d40f89213afe2bbe37dced99452e917dfb3598c8b1e9238e1e45411334d97f18e9cafe91404aa335b1d1cfb041b73c852b414019a11d512c94b0605151b",
      "type": "EthereumEip191Signature",
      "verificationMethod": "did:ethr:0x7a69:0x70997970C51812dc3A010C7d01b50e0d17dc79C8#controller"
    },
    "type": [
      "VerifiableCredential",
      "StudentCredential"
    ],
    "validFrom": "2026-12-02T13:52:46Z",
    "validUntil": "2027-12-02T13:52:46Z"
  }
}
```

Using the same code a second time: HTTP 404

```json
{
  "error": "OFFER_NOT_FOUND",
  "message": "This claim code is not valid or has already been used."
}
```

Recomputing the hash and recovering the signer locally (what every verifier does):

```json
{
  "recomputed_hash": "0x6d39ddfa0fe21e210eeb6cf80931ddecaeac3340d6d2d3f635ef19e737366b2f",
  "matches_proof_hash": true,
  "recovered_signer": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
  "issuer_in_credential": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8"
}
```

## 3. The verifier creates a request with a one-time nonce

**Input:** `POST /api/verifier/requests`

```json
{
  "verifier_name": "Demo Library",
  "requested_claims": [
    "enrollmentStatus",
    "institution"
  ]
}
```

**Output:**

```json
{
  "expires_at": 1796219866,
  "nonce": "0x0a57833f9f4b9cbec30dc3ed3b71d518c928352c3fcc6e3c3bf70b19f0ffeafb",
  "request_id": "req_FvDby7NB0h7xSbmk",
  "requested_claims": [
    "enrollmentStatus",
    "institution"
  ],
  "verifier_name": "Demo Library"
}
```

## 4. The student consents; the wallet signs and presents

The wallet signs this payload (its keccak-256 hash, EIP-191) with the student's key:

```json
{
  "payload": {
    "credentialHash": "0x6d39ddfa0fe21e210eeb6cf80931ddecaeac3340d6d2d3f635ef19e737366b2f",
    "holder": "did:ethr:0x7a69:0xdc75626cE2122685EB0Ca20b9d71BC4527B3CCBC",
    "nonce": "0x0a57833f9f4b9cbec30dc3ed3b71d518c928352c3fcc6e3c3bf70b19f0ffeafb",
    "requestId": "req_FvDby7NB0h7xSbmk",
    "type": "HolderProof"
  },
  "payload_hash": "0x15258ab5f6a4edd1ecd1a13a7791be80c222826203d7a1627f6cc307a92ebed6"
}
```

**Input:** `POST /api/verifier/presentations`

```json
{
  "type": "StudentPresentation",
  "holder": "did:ethr:0x7a69:0xdc75626cE2122685EB0Ca20b9d71BC4527B3CCBC",
  "requestId": "req_FvDby7NB0h7xSbmk",
  "nonce": "0x0a57833f9f4b9cbec30dc3ed3b71d518c928352c3fcc6e3c3bf70b19f0ffeafb",
  "verifiableCredential": "\u2026the credential from step 2\u2026",
  "holderProof": {
    "type": "EthereumEip191Signature",
    "payloadHash": "0x15258ab5f6a4edd1ecd1a13a7791be80c222826203d7a1627f6cc307a92ebed6",
    "signature": "0x6a0a90e32319798a7aee29b3d498c6c00e38827ad374f65a9e4d3163bda8d44240d1261a2f0024d97e0e2dd71030f0a77c81353020b6f5279fb733ac0ed881ca1c"
  }
}
```

**Output (access decision):**

```json
{
  "access": "granted",
  "checks": [
    {
      "id": "format",
      "label": "Format (valid JSON)",
      "status": "pass"
    },
    {
      "id": "schema",
      "label": "Required fields present",
      "status": "pass"
    },
    {
      "id": "validity",
      "label": "Within validity dates",
      "status": "pass"
    },
    {
      "id": "signature",
      "label": "Issuer signature genuine",
      "status": "pass"
    },
    {
      "id": "issuer_trusted",
      "label": "Issuer trusted on-chain",
      "status": "pass"
    },
    {
      "id": "status",
      "label": "Credential active on-chain",
      "status": "pass"
    },
    {
      "id": "holder",
      "label": "Holder proof and one-time request",
      "status": "pass"
    }
  ],
  "disclosed": {
    "enrollmentStatus": "enrolled",
    "institution": "Demo University"
  },
  "message": "All checks passed. Access granted.",
  "reason_code": "OK"
}
```

## 5. Replaying the same presentation

```json
{
  "access": "denied",
  "reason_code": "REQUEST_REPLAYED",
  "message": "This verification request has already been used. A presentation can only be used once."
}
```

## 6. An unauthorized account tries to revoke (rejected by the smart contract)

```json
{
  "caller": "0x6D9A5e7219fE5BEe6e61d23A9fb94F9719a470eC",
  "result": "reverted",
  "custom_error": "NotCredentialIssuer",
  "status_unchanged": "Active"
}
```

## 7. The issuer revokes the credential

**Input:** `POST /api/issuer/credentials/0x6d39ddfa0fe21e210eeb6cf80931ddecaeac3340d6d2d3f635ef19e737366b2f/revoke`  **Output:** HTTP 200

```json
{
  "credential_hash": "0x6d39ddfa0fe21e210eeb6cf80931ddecaeac3340d6d2d3f635ef19e737366b2f",
  "tx_hash": "0x00f6854b6132c79df508cbac0d5f259df65ab4debca75d7ff35bbade44d9418e"
}
```

```json
{
  "tx_hash": "0x00f6854b6132c79df508cbac0d5f259df65ab4debca75d7ff35bbade44d9418e",
  "block_number": 9,
  "status": "success",
  "from (signer)": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
  "to (contract)": "0x5FbDB2315678afecb367f032d93F642f64180aa3",
  "nonce": 6,
  "gas_used": 51321,
  "decoded_input": {
    "function": "revokeCredential",
    "args": {
      "credentialHash": "0x6d39ddfa0fe21e210eeb6cf80931ddecaeac3340d6d2d3f635ef19e737366b2f"
    }
  },
  "raw_input_length_bytes": 36,
  "events": [
    {
      "event": "CredentialRevoked",
      "args": {
        "credentialHash": "0x6d39ddfa0fe21e210eeb6cf80931ddecaeac3340d6d2d3f635ef19e737366b2f",
        "issuer": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
        "revokedBy": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8"
      }
    }
  ]
}
```

**On-chain status after revoking:**

```json
{
  "status": "Revoked",
  "issuer": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
  "issuedAt": 1796219564,
  "revokedAt": 1796219565
}
```

## 8. Presenting again after revocation

```json
{
  "access": "denied",
  "checks": [
    {
      "id": "format",
      "label": "Format (valid JSON)",
      "status": "pass"
    },
    {
      "id": "schema",
      "label": "Required fields present",
      "status": "pass"
    },
    {
      "id": "validity",
      "label": "Within validity dates",
      "status": "pass"
    },
    {
      "id": "signature",
      "label": "Issuer signature genuine",
      "status": "pass"
    },
    {
      "id": "issuer_trusted",
      "label": "Issuer trusted on-chain",
      "status": "pass"
    },
    {
      "detail": "REVOKED",
      "id": "status",
      "label": "Credential active on-chain",
      "status": "fail"
    },
    {
      "id": "holder",
      "label": "Holder proof and one-time request",
      "status": "skipped"
    }
  ],
  "disclosed": {},
  "message": "The issuer has revoked this credential.",
  "reason_code": "REVOKED"
}
```

## What this run shows

- Each state-changing step (issue, revoke) is one signed transaction, mined straight away into its own block (Hardhat's default *automine* mode); reads (`getCredentialStatus`) need no transaction.
- The transaction input carries only a function selector and a 32-byte hash. The student ID, programme and DID never reach the chain.
- The contract itself enforces permissions: the stranger's revoke was rejected with a custom error and the status did not change.
- The verifier returned only the two requested claims, rejected the replay, and denied access after revocation.
