# Decentralized Digital Identity: student credential prototype

A small university prototype of a student ID that the student controls. A university (the **issuer**) digitally signs a student credential. The student (the **holder**) keeps it in a browser wallet and chooses when to show it. A service (the **verifier**) grants access only if the signature is genuine, the issuer is trusted, and the credential has not been revoked. A local blockchain stores only the list of trusted issuers and each credential's status; it never stores personal data. All data in this project is synthetic, and the system is a demonstration, not a production identity platform.

**Course deliverable (Phase 02: Project Development):** [docs/phase-02-deliverable.md](docs/phase-02-deliverable.md). It maps each requirement to its evidence. See also [docs/blockchain-design.md](docs/blockchain-design.md) (participants, permissions, network type, validation and consensus) and [docs/sample-transaction-flow.md](docs/sample-transaction-flow.md) (a real captured transaction flow).

## What is in the box

| Part | Technology | Where |
| --- | --- | --- |
| Smart contract: trusted-issuer registry + credential status | Solidity 0.8.28, OpenZeppelin 5 `Ownable`, Hardhat 3 | `contracts/IdentityRegistry.sol` |
| Backend: issuer, wallet-claim and verifier APIs | Python, Flask, web3.py 7, eth-account, `jcs` (RFC 8785), SQLite | `backend/app/` |
| Frontend: Admin, Issuer, Wallet, Verifier, Activity pages | Plain HTML/CSS/JS, vendored ethers 6 (no CDN) | `backend/app/templates/`, `backend/app/static/` |
| Tests | Hardhat + Mocha (contract), pytest (backend, T1–T15 matrix), Playwright (browser) | `test/`, `backend/tests/` |
| Docs | Research, design, test report, security, demo script, report drafts | `docs/` |

## Prerequisites (Windows)

| Tool | Version | Check |
| --- | --- | --- |
| Node.js | 22.13 or newer (LTS) | `node --version` |
| Python | 3.11 or newer | `py --version` |
| Git | any recent | `git --version` |

## Quick start (Windows PowerShell)

Verified on Windows 11 with Node.js 24 and Python 3.13 (2026-12-02).

```powershell
# One-time setup (from the repo root)
npm install
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# Start everything: creates backend\.env with LOCAL test values if missing, starts the chain
# in a new window, deploys the contract, registers Demo University, starts Flask.
.\scripts\dev-up.ps1
```

Then open **http://127.0.0.1:5000**. The Admin and Issuer pages ask for `ADMIN_API_TOKEN` / `ISSUER_API_TOKEN`; open `backend\.env` yourself to copy them. Follow `docs/demo-script.md` for the 5-minute demo.

A 1-minute narrated demo video is in `docs/evidence/demo-1min/demo-1-minute.webm`. To record a new one against the running stack: `node scripts/record-demo.mjs`.

To watch the whole demo play itself in Chrome against the running stack (it saves screenshots and a video to `docs\evidence\live-demo\`):

```powershell
.\.venv\Scripts\python.exe scripts\run_demo.py --slow-mo 600
```

- Restarting the chain wipes it. Just run `.\scripts\dev-up.ps1` again.
- "running scripts is disabled": run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` and reopen PowerShell.
- `.\scripts\check-env.ps1` checks Node, Python, packages, the chain and chain ID, and prints PASS/FAIL with hints.
- `backend\.env` holds Hardhat's **publicly known** local test keys. Never use them on a real network, and never commit the file (it is git-ignored).

## Public demo link (hosted)



The app can be deployed as a public demo that anyone can try from a link. A free Render web service runs a Docker container with a **private** test chain and the app in public demo mode: no tokens, admin changes off, each visitor sees only their own credentials, rate limits, and a fresh demo after every restart. Step-by-step guide: [docs/deploy.md](docs/deploy.md). Files: `Dockerfile`, `render.yaml`, `scripts/serve_public.py`.

Try public mode on your own PC (kept on 127.0.0.1, chain on port 8547 so it doesn't clash with `dev-up`):

```powershell
$env:HOST = '127.0.0.1'; $env:CHAIN_PORT = '8547'; .\.venv\Scripts\python.exe scripts\serve_public.py
```

Then open http://127.0.0.1:10000.

## Running the tests

```powershell
.\scripts\run-all-tests.ps1            # everything; writes docs\test-report.md and docs\evidence\*
.\scripts\run-all-tests.ps1 -SkipE2E   # without the browser test
npx hardhat test                       # contract tests only
.\.venv\Scripts\python.exe -m pytest backend\tests -v             # backend + matrix + browser
.\.venv\Scripts\python.exe -m pytest backend\tests -m "not e2e"   # without the browser test
```

The browser test uses Playwright (`playwright-core`, installed by `npm install`) to drive your installed **Google Chrome**, so no browser download is needed. For the video recording it needs Playwright's small ffmpeg build once: `npx playwright-core install ffmpeg`. It saves screenshots to `docs\evidence\ui\` and a video of the run to `docs\evidence\demo-video\`. Backend tests start their own Hardhat node on a free port with fresh random keys; they never touch the dev chain or `backend\.env`.

## Project layout

```
contracts/IdentityRegistry.sol     smart contract
test/IdentityRegistry.test.ts      contract tests (25)
scripts/                           deploy.ts, seed-demo.ts, pii-scan.ts, new-dev-env.ts, smoke-tx.ts,
                                   dev-up.ps1, check-env.ps1, run-all-tests.ps1,
                                   secret_scan.py, make_test_report.py, smoke_read.py
backend/app/                       Flask app: config, chain, credentials, verification, db,
                                   admin, issuer, wallet, verifier, activity; templates; static
backend/tests/                     pytest: credentials, verification, T1-T15 matrix, browser e2e
docs/                              research, comparison, glossary, scope, requirements,
                                   architecture, data-model, contract-notes, security-and-limitations,
                                   test-report, demo-script, slides-outline, qa-prep, DECISIONS,
                                   evidence/, report/
```

## Known simplifications (disclosed)

- EIP-191 signature over RFC 8785 canonical JSON instead of W3C Data Integrity or VC-JWT proofs.
- No selective disclosure: the verifier receives the whole credential but shows and logs only the requested claims.
- One Flask app plays issuer, wallet-claim service and verifier.
- Static API tokens guard admin and issuer actions; plain HTTP on 127.0.0.1 only.
- The wallet key is stored unencrypted in browser localStorage, with no recovery.
- `did:ethr:0x7a69:<address>` identifiers without a DID resolver; the on-chain registry is the trust source.
- Not protected: phishing, malware, social engineering, stolen private keys. The chain does not prove that claims are true.

See `docs/security-and-limitations.md` for the full list and `docs/DECISIONS.md` for every design decision.
