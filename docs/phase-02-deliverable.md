# Phase 02: Project Development

**Decentralized Digital Identity Management and Theft Prevention**
Deliverable: working prototype with system design | Group: [group members]

**Proposed solution in one paragraph.** A university issues a digitally signed student credential. The student keeps it in a wallet that only the student controls and decides when to show it. A service such as a library verifies it before granting access. A blockchain smart contract stores only the list of trusted universities and whether each credential is active or revoked; it never stores personal data. All data used in the prototype is synthetic.

## 1. System architecture

![System architecture](report/img/fig-architecture.png)

- **Participants (top):** admin, issuer (Demo University), holder (student wallet in the browser), verifier (Demo Library).
- **Backend:** Python Flask service that signs credentials, runs the verification checks and sends blockchain transactions. Issuer and admin keys never leave it.
- **Off-chain storage:** SQLite for short-lived data (claim offers, request nonces, an audit log without personal data).
- **Blockchain:** an EVM chain running the IdentityRegistry smart contract (trusted issuers + credential status).

## 2. Workflow

![Workflow](report/img/fig-workflow.png)

The **credential** moves off-chain: university to student wallet to library. Only three kinds of **transactions** reach the chain: registering an issuer, anchoring a credential hash and revoking it. The library only **reads** the chain (free, no transaction). Access is granted only if all seven checks pass; any failure, or any blockchain error, means access is denied.

## 3. Participants, permissions and type of blockchain

| Participant | In the prototype | Blockchain role | Permissions |
| --- | --- | --- | --- |
| Admin | Contract owner | Sends transactions | Register and deactivate trusted issuers; may revoke any credential |
| Issuer | Demo University | Sends transactions | Anchor credential hashes while trusted; revoke its own credentials |
| Holder | Student wallet (browser) | No on-chain activity | Keeps its own key, DID and credentials; signs presentations off-chain; pays nothing |
| Verifier | Demo Library | Read-only | Free reads of issuer trust and credential status; no key needed |
| Anyone else | Any account | Read-only | Every write is rejected by the contract with a named error |

| Contract function | Who may call it | Rejected caller gets |
| --- | --- | --- |
| registerIssuer(address, name) | Owner (admin) only | OwnableUnauthorizedAccount |
| deactivateIssuer(address) | Owner only | OwnableUnauthorizedAccount |
| issueCredential(hash) | A currently trusted issuer; hash must be non-zero and new | NotTrustedIssuer / ZeroHash / CredentialAlreadyExists |
| revokeCredential(hash) | The issuer that anchored it, or the owner | NotCredentialIssuer / CredentialNotActive |
| isTrustedIssuer, getIssuer, getCredentialStatus | Anyone (free read, no transaction) | - |

**Type of blockchain.** The prototype runs on a **private**, single-node EVM development chain (Hardhat, chain ID 31337) on one computer. It is free, fast and isolated. For real use we recommend a **consortium (permissioned) blockchain** run jointly by universities and an accreditation body, with read access for verifiers:
- Universities already know and trust each other, which suits proof-of-authority consensus among known members.
- No single university owns the record, and new members can be voted in (this replaces our single admin key).
- There are no public transaction fees, and hashes and timestamps are not exposed to the whole world.

A public blockchain would also work because only hashes are stored, but it adds fees and public traceability.

## 4. Data stored on-chain and off-chain

| Stored on-chain (visible to anyone who can read the chain) | Stored off-chain |
| --- | --- |
| Trusted issuer addresses and their active flag | The credential itself (student ID, programme, enrolment status, holder DID): only in the student's wallet |
| Issuer organisation name (in the IssuerRegistered event) | Issuer and admin private keys: backend configuration only |
| Each credential's hash, status (None / Active / Revoked), issuer and timestamps | Student's private key: the student's browser only |
| Events: issuer registered/deactivated, credential issued/revoked | Claim codes (stored hashed), verifier nonces, audit log with a 10-character hash prefix |

**Why only a hash:** the chain is public and permanent. A hash proves that this exact credential was issued and is still active without revealing anything inside it. Each credential contains a random ID, so the hash cannot be guessed from a student number. A scan of every block, transaction and event log in our tests found no personal data.

## 5. Transaction validation, consensus and smart contract

**Smart contract (IdentityRegistry.sol):** a trusted-issuer registry plus a credential-status registry, built on OpenZeppelin's Ownable access control. Every rejected input has a named error and every change emits an event (see the permission table in section 3).

**How a transaction is validated:**
- **Build:** the backend creates the transaction (function + 32-byte hash, nonce, gas limit, chain ID).
- **Sign:** it signs the transaction with the issuer's private key.
- **Node check:** the node verifies the signature (which identifies the sender), the nonce and that gas can be paid.
- **Contract rules:** the contract checks permission and input. If a rule fails, the transaction reverts and nothing changes.
- **Block:** the accepted transaction is included in a block, an event is recorded and the backend confirms the receipt.

**Consensus:**
- **Prototype:** Hardhat's default automine mode mines each transaction immediately on one node. There is no multi-party consensus, which is a stated limitation of the prototype.
- **Public Ethereum:** uses proof-of-stake (validators stake ETH, propose and vote on blocks).
- **Recommended consortium:** uses proof-of-authority such as QBFT, where known university validators produce blocks with immediate finality.

**Credential verification is separate** from transaction validation. The verifier runs seven off-chain checks (format, required fields, validity dates, issuer signature, issuer trusted on-chain, credential active on-chain, holder proof with a one-time nonce) and only reads the chain.

## 6. Prototype and sample transaction flow

We built a working prototype with Admin, Issuer, Wallet, Verifier and Activity web pages, a Flask backend, SQLite and the Solidity contract on a local Hardhat chain. One command starts everything. The table shows a real run captured from the prototype:

| Step | Input | Real output |
| --- | --- | --- |
| Issue | Holder DID, student ID DEMO-0042, programme, status 'enrolled' | Claim code, credential hash, transaction mined in block 8; on-chain status Active |
| Claim | One-time claim code | The signed credential; reusing the code returns HTTP 404 OFFER_NOT_FOUND |
| Request | Verifier asks for enrolment status + institution | Request ID and a one-time random nonce |
| Present | Credential + holder signature over the nonce | ACCESS GRANTED, 7 of 7 checks passed, only the two requested claims returned |
| Replay | The same presentation again | DENIED: REQUEST_REPLAYED |
| Attack | A stranger account calls revokeCredential | Reverted with NotCredentialIssuer; status stays Active |
| Revoke | Issuer revokes | Transaction mined in block 9; on-chain status Revoked |
| Present again | New request, same credential | DENIED: REVOKED |

![Access granted](report/img/ui-granted.png)

![Access denied, revoked](report/img/ui-revoked.png)

## 7. Test cases, results and screenshots

| Test suite | Passed | Failed |
| --- | --- | --- |
| Smart contract tests (Hardhat + Mocha) | 25 | 0 |
| Test matrix T1-T15 (17 cases) | 17 | 0 |
| Other backend, public-mode and browser end-to-end tests | 94 | 0 |
| Personal-data scan of every block, transaction, event log, backend log and audit table | Pass | - |
| Secret scan of the full git history and frontend files | Pass | - |

| ID | Test case | Expected | Actual result |
| --- | --- | --- | --- |
| T1 | Valid credential from a trusted issuer | Access granted | Granted (OK) |
| T2 | Content changed after signing | BAD_SIGNATURE | Denied, BAD_SIGNATURE |
| T3 | Signed by an unregistered key | UNTRUSTED_ISSUER | Denied, UNTRUSTED_ISSUER |
| T4 | Revoked by its issuer | REVOKED | Denied, REVOKED (revoke tx recorded) |
| T5 | Unauthorized account tries to revoke | Transaction reverts | Reverted: NotCredentialIssuer |
| T6 | Unauthorized account tries to register an issuer | Transaction reverts | Reverted: OwnableUnauthorizedAccount |
| T7 | No credential / incomplete presentation | MISSING_CREDENTIAL / SCHEMA_INVALID | Both as expected |
| T8 | Personal data on-chain or in logs | Found nowhere | 0 hits (scanner positive control found) |
| T9 | Expired credential | EXPIRED | Denied, EXPIRED |
| T10 | Issuer deactivated after issuing | UNTRUSTED_ISSUER | Denied, UNTRUSTED_ISSUER |
| T11 | Same presentation submitted twice | REQUEST_REPLAYED | First granted, second denied |
| T12 | Signed by a different holder key | HOLDER_MISMATCH | Denied, HOLDER_MISMATCH |
| T13 | Signed by a trusted issuer but never anchored | NOT_ANCHORED | Denied, NOT_ANCHORED |
| T14 | Malformed JSON and oversized input | MALFORMED, no stack trace | Both as expected |
| T15 | Blockchain stopped during verification | CHAIN_UNAVAILABLE (fail closed) | Denied, CHAIN_UNAVAILABLE |

All tests above were run on the prototype. Not tested: a real multi-node consensus network, the hosted container build, performance at scale and usability with real users. **Evaluation plan** for the next phase: a short usability session with 3-5 classmates using the demo, measuring time to complete the flow and whether they understood the consent screen and denial reasons.

## 8. Comparison with a conventional database

| | Conventional student database | Our prototype |
| --- | --- | --- |
| Where student data lives | Central university database | Student's wallet; server deletes its copy after the claim |
| Verification | Ask the university each time | Check the signature and read status from the chain |
| Forgery / tampering | Database access control | Detected by signature + trusted-issuer registry |
| Stolen copy of the data | Reusable | Useless without the student's key |
| Lost device or key | Easy recovery | Identity lost; must be re-issued (worse) |
| Usability | Familiar log-in | Keys, DIDs and consent screens (worse) |

**Benefits:** less central personal data to breach, student-controlled sharing, independent verification and tamper-evident revocation. **Limitations:**
- No key recovery; a stolen key or a phishing attack still works.
- The blockchain proves who signed a credential, not that its claims are true.
- No selective disclosure: the verifier receives the whole credential.
- The prototype chain has no real consensus.
