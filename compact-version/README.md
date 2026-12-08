# Decentralized Digital Identity: student credential prototype

A university (**issuer**) signs a student credential, the student (**holder**) keeps it in a browser wallet and shares it only with consent, and a library (**verifier**) grants access only if the signature is genuine, the issuer is trusted on the blockchain and the credential is not revoked. The blockchain stores only trusted issuers and each credential's hash and status, never personal data. All data is synthetic.

## Files

| File | What it does |
| --- | --- |
| `contracts/IdentityRegistry.sol` | Smart contract: trusted-issuer registry + credential status (owner-only issuer management, issuer/owner revocation) |
| `test/IdentityRegistry.test.ts` | Contract tests, including unauthorized calls and an ABI privacy check |
| `scripts/deploy.ts` | Deploys the contract, registers Demo University, writes the backend config |
| `backend/app.py` | Flask backend: credential signing (RFC 8785 + keccak-256 + EIP-191), blockchain access, the 7 ordered verification checks (fail closed), REST API |
| `backend/test_app.py` | Backend tests: T1-T15 style cases (tampered, untrusted, revoked, replay, wrong holder, expired, chain down, ...) |
| `backend/templates/index.html`, `backend/static/app.js`, `style.css` | One-page UI: Admin, Issuer, Wallet, Verifier, Activity (`ethers.umd.min.js` is the vendored ethers v6 library) |
| `run.ps1` | Starts the chain, deploys and starts the web app |

## Run (Windows PowerShell)

Needs Node.js 22.13+ and Python 3.11+.

```powershell
npm install
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\run.ps1
```

Open http://127.0.0.1:5000. The first run creates `backend/.env` with **local test values**. Copy `ADMIN_API_TOKEN` and `ISSUER_API_TOKEN` from it into the Admin and Issuer tabs.

**Demo:**
1. **Wallet:** copy your DID.
2. **Issuer:** paste the DID and issue a credential.
3. **Wallet:** claim it with the code.
4. **Verifier:** create a request.
5. **Wallet:** load the request and click Share.
6. **Verifier:** ACCESS GRANTED.
7. **Issuer:** revoke, then present again. The Verifier shows ACCESS DENIED (REVOKED).

## Tests

```powershell
npx hardhat test                                   # contract tests
.\.venv\Scripts\python.exe -m pytest backend -q    # backend tests (start their own test chain)
```

## Known limitations

- EIP-191 signature instead of a W3C proof suite.
- No selective disclosure.
- One server plays issuer, claim service and verifier.
- Static API tokens.
- The wallet key is stored unencrypted in the browser, with no recovery.
- Local single-node chain, so there is no real consensus.
- Phishing, malware and stolen keys are not prevented.
- The blockchain proves who signed a credential, not that its claims are true.
