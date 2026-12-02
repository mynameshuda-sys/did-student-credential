# Decentralized Digital Identity: student credential prototype

A small university prototype of a student ID that the student controls. A university (the issuer) digitally signs a student credential; the student (the holder) keeps it in a browser wallet and chooses when to show it; a service (the verifier) grants access only if the signature is genuine, the issuer is trusted, and the credential has not been revoked. A local blockchain stores only the list of trusted issuers and each credential's status. It never stores personal data. All data in this project is synthetic, and the system is a demonstration, not a production identity platform.

## Quick start (Windows PowerShell)

Verified on Windows 11 with Node.js 24 and Python 3.13 (2026-12-02).

```powershell
# One-time setup
npm install
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
npx hardhat run scripts/new-dev-env.ts      # creates backend\.env with LOCAL test values (only if missing)

# Window 1: local blockchain (chain ID 31337, http://127.0.0.1:8545)
npx hardhat node

# Window 2: check everything is ready, then run the smoke test
.\scripts\check-env.ps1
npx hardhat run scripts/smoke-tx.ts --network localhost
.\.venv\Scripts\python.exe scripts\smoke_read.py <txHash printed above>
```

If PowerShell says "running scripts is disabled", run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` and reopen PowerShell.
