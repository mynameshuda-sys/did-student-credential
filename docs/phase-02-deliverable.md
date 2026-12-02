# Phase 02: Project Development

**Project:** Decentralized Digital Identity Management and Theft Prevention: a university student-credential prototype
**Deliverable type:** working prototype, with system design, sample transaction flow, tests and evaluation

All data in this project is synthetic. Every number below comes from `docs/test-report.md` (generated from real test output on 2026-12-02) or from a real run captured in `docs/sample-transaction-flow.md`.

## Requirement checklist

| # | Phase 02 requirement | Where it is answered | Status |
| --- | --- | --- | --- |
| 1 | System architecture diagram (components and participants) | §1 below; full version in `docs/architecture.md` (a), (b) | ✅ |
| 2 | Workflow diagram (how records and transactions move) | §2 below; sequence diagram with failure branches in `docs/architecture.md` (c) | ✅ |
| 3 | Network participants, permissions, type of blockchain | §3 below; full analysis in `docs/blockchain-design.md` §1–3 | ✅ |
| 4 | What data is on-chain and off-chain | §4 below; `docs/architecture.md` (d), `docs/contract-notes.md` | ✅ |
| 5 | Transaction validation / consensus and smart-contract functionality | §5 below; `docs/blockchain-design.md` §4, `docs/contract-notes.md` | ✅ |
| 6 | Prototype, simulation or sample transaction flow | §6 below; working app (`README.md`), real trace in `docs/sample-transaction-flow.md`, demo video | ✅ |
| 7 | Test cases, sample inputs/outputs, screenshots or evaluation plan | §7 below; `docs/test-report.md`, `docs/evidence/` | ✅ |
| 8 | Comparison with the existing process or a conventional database, benefits and limitations | §8 below; `docs/comparison.md`, `docs/security-and-limitations.md` | ✅ |

---

## 1. System architecture

A student ID the student controls. **Demo University** (issuer) signs a credential, the **student wallet** (holder) keeps it and decides when to share it, and **Demo Library** (verifier) checks it. A **smart contract** on a blockchain keeps only the list of trusted issuers and the active/revoked status of each credential's hash.

```mermaid
flowchart LR
  subgraph Browser["Browser pages"]
    A[Admin]
    I[Issuer]
    W["Student wallet<br/>(holder key + credentials)"]
    V[Verifier]
  end
  subgraph Backend["Flask backend"]
    API["REST API"]
    CR["Signing + hashing<br/>(RFC 8785, keccak-256, EIP-191)"]
    VR["Verification<br/>(7 ordered checks, fail closed)"]
    CH["web3.py chain client"]
  end
  DB[("SQLite<br/>short-lived app data,<br/>no personal data in logs")]
  subgraph Chain["EVM blockchain (local Hardhat node)"]
    SC["IdentityRegistry.sol<br/>trusted issuers + credential status"]
  end
  A & I & W & V --> API
  API --> CR & VR & DB
  VR --> CH
  API --> CH
  CH --> SC
```

Components: Solidity smart contract (OpenZeppelin `Ownable`), Python Flask backend, SQLite, four web pages in plain HTML/JS with a vendored ethers.js. Participants: Admin, Issuer, Holder, Verifier (§3).

## 2. Workflow

```mermaid
flowchart TD
  S1["1. Admin registers Demo University<br/>on-chain (owner only)"] --> S2
  S2["2. Student wallet creates its own key + DID"] --> S3
  S3["3. University builds + signs the credential;<br/>anchors its HASH on-chain as Active"] --> S4
  S4["4. Student claims it once with a code;<br/>server deletes its copy"] --> S5
  S5["5. Library creates a request:<br/>needed claims + one-time nonce"] --> S6
  S6["6. Wallet shows what will be shared;<br/>student consents; wallet signs the nonce"] --> S7
  S7{"7. Verifier checks: format, dates,<br/>signature, issuer trusted, status Active,<br/>holder proof + nonce"}
  S7 -- all pass --> G["ACCESS GRANTED<br/>(only requested claims shown)"]
  S7 -- any fails / chain error --> D["ACCESS DENIED<br/>with a plain reason code"]
  R["University revokes:<br/>status Revoked on-chain"] -.-> S7
```

Records move like this. The **credential** goes issuer → student wallet → verifier, always off-chain. The **transactions** (register issuer, anchor hash, revoke) go backend → blockchain. The **status reads** go verifier → blockchain, free and with no transaction. The detailed sequence diagram, with every failure branch, is in `docs/architecture.md` (c).

## 3. Participants, permissions and type of blockchain

| Participant | Blockchain role | Permissions (enforced by the contract) |
| --- | --- | --- |
| Admin (contract owner) | Sends transactions | Register and deactivate issuers; revoke any credential |
| Issuer (university) | Sends transactions | Anchor credential hashes while trusted; revoke its own (even after deactivation) |
| Holder (student) | No on-chain activity | Signs presentations off-chain only; pays nothing |
| Verifier (library) | Read-only | Free view calls: `isTrustedIssuer`, `getCredentialStatus` |
| Anyone else | Read-only | Every write attempt is rejected with a named error (tested: T5, T6) |

**Type of blockchain:**
- **Prototype:** a private, single-node EVM development chain (Hardhat, chain ID 31337). It is free, fast and isolated, and the project guide allows a local EVM chain.
- **Recommended for real use:** a **consortium (permissioned) blockchain** run by universities and an accreditation body, using proof-of-authority (e.g. QBFT) with read access for verifiers. Universities already know and trust each other, no single university controls the record, there are no fees, and hashes are not public to the whole world.
- **Alternative:** a public chain, which works because only hashes are stored, at the cost of fees and public correlation.

Full comparison of public, private and consortium options, with sources: `docs/blockchain-design.md` §3.

## 4. Data on-chain and off-chain

| On-chain (public to anyone who can read the chain) | Off-chain |
| --- | --- |
| Trusted issuer addresses and active flags | The credential itself (student ID, programme, enrolment status, holder DID): in the student's wallet only |
| Organisation name (in the `IssuerRegistered` event only) | Issuer and admin private keys: backend configuration |
| Each credential's **hash**, status (None / Active / Revoked), issuing issuer, timestamps | Holder private key: the student's browser |
| Events: issuer registered/deactivated, credential issued/revoked | Claim codes (stored hashed), verifier nonces, audit log (10-character hash prefix only) |

Why only a hash: the chain is public and permanent. The hash proves that *this exact* credential was issued and is still active, and it contains a random UUID, so it cannot be guessed from a student number. A scan of every block, transaction input and event log found **no** personal data, and a positive control proved the scanner works (`docs/evidence/pii-scan.txt`).

## 5. Transaction validation, consensus and smart contract

**Smart contract (`contracts/IdentityRegistry.sol`):**
- `registerIssuer` and `deactivateIssuer`: owner only.
- `issueCredential(hash)`: trusted issuers only; the hash must be non-zero and new.
- `revokeCredential(hash)`: the anchoring issuer or the owner.
- Free reads: `isTrustedIssuer`, `getIssuer`, `getCredentialStatus`.

Every rejected input has a named error, and every change emits an event (`docs/contract-notes.md`).

**How a transaction is validated:**
1. The backend builds the transaction (function + 32-byte hash, nonce, gas limit, chain ID) and signs it with the issuer key.
2. The node checks the signature, the nonce and that the sender can pay for gas.
3. The contract's rules run. If the caller is not allowed, or the input is invalid, the transaction reverts with a named error and nothing changes.
4. The accepted transaction is placed in a block, and the backend confirms the receipt.

In the captured run, the stranger's revoke attempt was rejected with `NotCredentialIssuer`, and issue and revoke landed in blocks 8 and 9 (`docs/sample-transaction-flow.md`).

**Consensus:**
- **Prototype:** Hardhat's *automine* (on by default) mines each transaction immediately on a single node, so the prototype shows **no multi-party consensus**. This is stated honestly as a limit.
- **Public Ethereum:** proof-of-stake. Staked validators propose blocks in 12-second slots, and blocks are finalized by two-thirds of stake.
- **Recommended consortium:** proof-of-authority (QBFT). Known university validators give immediate finality and need at least four validators to be Byzantine fault tolerant.

Sources and details: `docs/blockchain-design.md` §4.

**Two kinds of validation:**
- **Blockchain transaction validation:** checks a registry change, as above.
- **Credential verification:** the verifier's 7 checks, off-chain, reading the chain without a transaction.

## 6. Prototype and sample transaction flow

- **Working prototype:** start with `.\scripts\dev-up.ps1` and open http://127.0.0.1:5000. It has Admin, Issuer, Wallet, Verifier and Activity pages (`README.md`, `docs/demo-script.md`).
- **Hosted demo option:** Docker + Render with a private chain and a public demo mode (`docs/deploy.md`).
- **Real sample transaction flow:** `docs/sample-transaction-flow.md`, captured from the running system. It shows every input and output, both transaction receipts (block, signer, gas, decoded input) and events:

| Step | Input | Output (real) |
| --- | --- | --- |
| Issue | holder DID, student ID `DEMO-0042`, programme, status | claim code, credential hash, transaction in block 8; on-chain status **Active** |
| Claim | claim code | the signed credential; same code again: **HTTP 404 OFFER_NOT_FOUND** |
| Request | verifier name, claims `enrollmentStatus` + `institution` | request ID + one-time nonce |
| Present | credential + holder signature over the nonce | **ACCESS GRANTED**, 7/7 checks, only the 2 requested claims |
| Replay | same presentation again | **DENIED: REQUEST_REPLAYED** |
| Unauthorized revoke | stranger account | **reverted: NotCredentialIssuer**, status still Active |
| Revoke | issuer | transaction in block 9; on-chain status **Revoked** |
| Present again | new request | **DENIED: REVOKED** |

- **Demo video (60 s, captioned):** `docs/evidence/demo-1min/demo-1-minute.webm`.

## 7. Test cases, results and screenshots

| Suite | Passed | Failed |
| --- | --- | --- |
| Smart contract tests (Hardhat + Mocha) | 25 | 0 |
| Test matrix T1–T15 (17 cases) | 17 | 0 |
| Other backend, public-mode and browser tests | 93 | 0 |
| PII scan (whole chain, backend log, audit table) | pass | — |
| Secret scan (full git history, frontend files) | pass | — |

Test matrix T1–T15 (expected = actual for all):
- T1 valid credential → granted.
- T2 modified → `BAD_SIGNATURE`.
- T3 unregistered key → `UNTRUSTED_ISSUER`.
- T4 revoked → `REVOKED`.
- T5 / T6 unauthorized revoke / register → transaction reverts.
- T7 missing or incomplete → `MISSING_CREDENTIAL` / `SCHEMA_INVALID`.
- T8 no personal data anywhere.
- T9 expired → `EXPIRED`.
- T10 issuer deactivated → `UNTRUSTED_ISSUER`.
- T11 replay → `REQUEST_REPLAYED`.
- T12 different holder key → `HOLDER_MISMATCH`.
- T13 never anchored → `NOT_ANCHORED`.
- T14 malformed / oversized → `MALFORMED`, no stack trace.
- T15 chain stopped → `CHAIN_UNAVAILABLE`, denied.

Full table with actual outputs: `docs/test-report.md`. Screenshots: `docs/evidence/live-demo/`, `docs/evidence/ui/`. Re-run everything with `.\scripts\run-all-tests.ps1`.


## 8. Comparison with a conventional student-ID database

| | Conventional database | This prototype |
| --- | --- | --- |
| Where student data lives | University database, queried by every service | Student's wallet; server deletes its copy after the claim |
| What the library learns | Whatever the database API returns | Only the requested claims are shown and logged |
| Checking a credential | Ask the university each time | Check the signature, plus read status from the chain |
| Tampering / forgery | Prevented by database access control | Detected by signature + trusted-issuer registry (T2, T3) |
| Stolen data file | Reusable | Useless without the student's key (T12) |
| Lost device / key | Log in again elsewhere | Identity lost; must be re-issued (**worse**) |
| Phishing / stolen key | Password reset | Not prevented (**worse**) |
| Usability | Familiar log-in | Keys, DIDs, codes, consent screens (**worse**) |

**Benefits:** less central personal data to breach, the student controls sharing, verification doesn't depend on the university being online, tamper-evident revocation, and copied or replayed credentials are rejected.

**Limitations:**
- There is no key recovery, and a stolen key or phishing still works.
- The blockchain proves who signed a credential, not that its claims are true.
- There is no selective disclosure.
- A single admin key governs the trusted list (a consortium would fix this).
- Public hashes and timing can be linked.
- The prototype chain has no real consensus.

Full discussion: `docs/comparison.md` and `docs/security-and-limitations.md`.
