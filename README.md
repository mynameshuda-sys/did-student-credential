# Decentralized Digital Identity Management and Theft Prevention

**A blockchain-based student credential prototype**

Repository: https://github.com/mynameshuda-sys/did-student-credential

## About the project

Identity data stored in central databases is a prime target for theft: one breach can expose millions of people. This project explores **decentralized identity** as an alternative, using a university scenario:

- **Demo University (issuer)** creates a student credential and digitally signs it.
- **The student (holder)** keeps it in a browser wallet that only the student controls, and shares it only after giving consent.
- **Demo Library (verifier)** checks the credential before granting access. It checks that the signature is genuine, that the university is on the trusted list and that the credential has not been revoked.
- **A smart contract on a blockchain** keeps the list of trusted universities and the status (active or revoked) of each credential's fingerprint (hash). **No personal data is ever stored on the blockchain.**

All people and data in the project are synthetic. It is a university prototype, not a production identity system.

![System architecture](screenshots/architecture.png)

## Objectives

1. Let a trusted university be registered on-chain and issue digitally signed student credentials.
2. Let the student hold the credential in a personal wallet and present it only with explicit consent.
3. Let a verifier check the signature, the issuer's trust and the revocation status, and grant access only if every check passes.
4. Keep all personal data off the blockchain and block unauthorized contract actions.
5. Test the system against valid and attack cases and report its limitations honestly.

## Features

- **Trusted-issuer registry.** Only the contract owner (admin) can add or deactivate universities.
- **Credential issuance.**
  - The credential is JSON shaped like a W3C Verifiable Credential.
  - It is converted to canonical JSON (RFC 8785), hashed with keccak-256 and signed (EIP-191).
  - Only the hash is recorded on-chain.
- **One-time claim code.** The student collects the credential once, and the server then deletes its copy.
- **Student wallet.** It creates the student's own key and DID (`did:ethr:0x7a69:<address>`) in the browser and stores credentials locally.
- **Consent screen.** The wallet shows exactly which claims will be shared before anything is sent.
- **Holder binding.** The wallet signs the verifier's one-time nonce, so a copied credential file or a replayed presentation is rejected.
- **Verification in 7 ordered checks:**
  - format;
  - required fields;
  - validity dates;
  - issuer signature;
  - issuer trusted on-chain;
  - credential active on-chain;
  - holder proof with a one-time request.

  Each failure gives a clear reason code. **Any error denies access** (fail closed).
- **Revocation on-chain.** Only the issuing university, or the owner, can revoke a credential.
- **Data minimisation.** The verifier shows and logs only the claims it asked for; the audit log keeps only a short hash prefix.
- **Credential-only check** for pasted credentials (detects tampering), clearly marked as *not* an access decision.
- **Activity page** listing every on-chain event, with addresses and hashes only.
- **Security:**
  - API tokens on admin and issuer actions;
  - strict Content-Security-Policy, with no inline or CDN scripts;
  - all values rendered as text;
  - the server runs on 127.0.0.1 only;
  - keys are kept out of git.

## How it works

![Workflow](screenshots/workflow.png)

1. The admin registers Demo University on the blockchain.
2. The student's wallet creates its own key and DID.
3. The university signs a credential for that DID and records its hash on-chain as **Active**.
4. The student claims it with a one-time code.
5. The library creates a request (which claims it needs, plus a one-time nonce).
6. The student reviews the consent screen and clicks **Share**; the wallet signs the nonce.
7. The library runs the 7 checks and shows **ACCESS GRANTED** or **ACCESS DENIED** with the reason.
8. If the university revokes the credential, every later check returns **REVOKED**.

## Technologies used

| Layer | Technologies |
| --- | --- |
| Blockchain | Hardhat 3 local EVM node (chain ID 31337), Solidity 0.8.28, OpenZeppelin Contracts 5.6 (`Ownable`) |
| Backend | Python 3.11+, Flask 3.1, web3.py 7.16, eth-account 0.14 (EIP-191 signatures), jcs 0.3 (RFC 8785), SQLite |
| Frontend | HTML, CSS, JavaScript, ethers.js 6.17 (bundled locally, no CDN) |
| Testing | Mocha + Chai (contract), pytest (backend and attack test matrix), Playwright with Google Chrome (browser end-to-end) |
| Standards | W3C Verifiable Credentials 2.0 (data shape), W3C DID syntax, RFC 8785, EIP-191 |

## Requirements and dependencies

**Install first:**

| Tool | Version | Check with |
| --- | --- | --- |
| Node.js | 22.13 or newer | `node --version` |
| Python | 3.11 or newer | `py --version` |
| Git | any recent version | `git --version` |
| Google Chrome | any recent version (only for the browser test) | — |

**Node packages** (`package.json`, installed by `npm install`): `hardhat`, `@nomicfoundation/hardhat-toolbox-mocha-ethers`, `@openzeppelin/contracts`, `ethers`, `chai`, `mocha`, `typescript`, `playwright-core`.

**Python packages** (`backend/requirements.txt`, installed with pip): `flask`, `web3`, `eth-account`, `jcs`, `python-dotenv`, `pytest`, `requests`, `waitress`.

## Installation

Run in **Windows PowerShell** from the project folder:

```powershell
git clone https://github.com/mynameshuda-sys/did-student-credential.git
cd did-student-credential
npm install
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

If PowerShell says "running scripts is disabled", run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and reopen PowerShell.

## Running the project

```powershell
.\scripts\dev-up.ps1
```

This one command does five things:
1. Creates `backend\.env` with local test values (first run only).
2. Starts the local blockchain in a new window.
3. Deploys the smart contract.
4. Registers Demo University.
5. Starts the web app.

Then open **http://127.0.0.1:5000**.

**Using the app:**
1. Open `backend\.env` and copy `ADMIN_API_TOKEN` and `ISSUER_API_TOKEN`. The Admin and Issuer pages ask for them.
2. **Wallet:** copy your DID.
3. **Issuer:** paste the token and the DID, then click *Sign, anchor and create claim code*.
4. **Wallet:** enter the claim code and click *Claim*.
5. **Verifier:** click *Create request* and copy the request ID.
6. **Wallet:** paste the request ID, click *Load request*, check the consent screen and click *Share*.
7. **Verifier:** shows **ACCESS GRANTED**.
8. **Issuer:** click *Revoke*, then repeat steps 5–6. The Verifier now shows **ACCESS DENIED – REVOKED**.

To stop, close the blockchain window and press Ctrl+C in PowerShell. Restarting gives a fresh, empty blockchain.

`backend\.env` contains Hardhat's publicly known **test** keys for the local chain only. It is git-ignored and must never be used on a real network.

## Running the tests

```powershell
.\scripts\run-all-tests.ps1                                       # all tests + privacy and secret scans; writes docs\test-report.md
npx hardhat test                                                   # smart contract tests
.\.venv\Scripts\python.exe -m pytest backend\tests -m "not e2e"    # backend tests without the browser test
```

**Latest results:**
- 25 smart contract tests passed.
- 17 attack test-matrix cases (T1–T15) passed.
- 94 other backend and browser tests passed.
- The personal-data scan found no personal data on-chain or in logs.
- The secret scan found no keys in git.

Full table: [docs/test-report.md](docs/test-report.md).

| Test | Expected result |
| --- | --- |
| T1 Valid credential | Access granted |
| T2 Credential changed after signing | BAD_SIGNATURE |
| T3 Unregistered issuer key | UNTRUSTED_ISSUER |
| T4 Revoked credential | REVOKED |
| T5 / T6 Unauthorized revoke / register | Transaction reverts |
| T7 Missing or incomplete presentation | MISSING_CREDENTIAL / SCHEMA_INVALID |
| T8 Personal data on-chain or in logs | None found |
| T9 Expired credential | EXPIRED |
| T10 Issuer deactivated | UNTRUSTED_ISSUER |
| T11 Replayed presentation | REQUEST_REPLAYED |
| T12 Different holder key | HOLDER_MISMATCH |
| T13 Never recorded on-chain | NOT_ANCHORED |
| T14 Malformed or oversized input | MALFORMED |
| T15 Blockchain stopped | CHAIN_UNAVAILABLE (access denied) |

## Screenshots

All screenshots are in the [`screenshots/`](screenshots) folder.

| | |
| --- | --- |
| ![Admin: trusted issuer](screenshots/02-admin-trusted-issuer.png) Admin: Demo University is a trusted issuer | ![Issuer: claim code](screenshots/04-issuer-sign-and-anchor.png) Issuer: credential signed and anchored, claim code shown |
| ![Wallet: credential](screenshots/05-wallet-credential-claimed.png) Wallet: credential claimed | ![Wallet: consent](screenshots/07-wallet-consent.png) Wallet: consent screen before sharing |
| ![Access granted](screenshots/08-access-granted.png) Verifier: ACCESS GRANTED | ![Access denied](screenshots/10-access-denied-revoked.png) Verifier: ACCESS DENIED after revocation |
| ![Tampered credential](screenshots/11-tampered-bad-signature.png) Tampered credential rejected (BAD_SIGNATURE) | ![On-chain activity](screenshots/12-activity-onchain.png) On-chain activity: hashes and addresses only |

## Project structure

```
contracts/IdentityRegistry.sol    smart contract (trusted issuers + credential status)
test/                             smart contract tests
scripts/                          deploy, seed and start-up scripts, privacy and secret scans, test report
backend/app/                      Flask backend: credentials, verification, blockchain access, API, web pages
backend/tests/                    backend, attack-matrix and browser tests
compact-version/                  the same application in a shorter form (one backend file, one-page UI)
screenshots/                      screenshots of the working project
docs/                             research, design, data model, test report, security analysis, final reports
```

`compact-version/` contains the same features in about 1,400 lines, with its own README and `run.ps1`.

## Public demo link (hosted)

The app can also be deployed as a public demo that anyone can try from a link. A free Render web service runs a Docker container with a **private** test chain and the app in public demo mode:
- No tokens are needed.
- Admin changes are turned off.
- Each visitor sees only their own credentials.
- Requests are rate-limited.
- Every restart gives a fresh demo.

Guide: [docs/deploy.md](docs/deploy.md). Files: `Dockerfile`, `render.yaml`, `scripts/serve_public.py`.

## Limitations

- The signature format is EIP-191 over canonical JSON, not a W3C Data Integrity or VC-JWT proof.
- No selective disclosure: the verifier receives the whole credential, though it shows and logs only the requested claims.
- One server plays the issuer, claim-service and verifier roles; static API tokens protect admin and issuer actions.
- The wallet key is stored unencrypted in the browser, and there is no key recovery.
- The prototype uses a single local blockchain node, so there is no multi-party consensus.
- Phishing, malware and stolen keys are not prevented. The blockchain proves who signed a credential and whether it was revoked, not that its claims are true.

Full analysis: [docs/security-and-limitations.md](docs/security-and-limitations.md).
