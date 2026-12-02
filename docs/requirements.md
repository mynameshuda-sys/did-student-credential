# Requirements

**In plain language:** this is the list of things the prototype must do (functional) and the qualities it must have (non-functional). Each one says how we will prove it.

Roles: **Admin** (contract owner), **Issuer** (Demo University), **Holder** (student wallet), **Verifier** (Demo Library).

## Functional requirements

| ID | Requirement | How we will test it |
| --- | --- | --- |
| FR-1 | **Issuer registration.** The admin can register an issuer (address + organisation name) on-chain, list issuers and deactivate one. Only the contract owner can do this. | Contract tests: owner registers / deactivates; non-owner reverts with `OwnableUnauthorizedAccount`; duplicate and zero address rejected. API test: `/api/admin/issuers` requires `X-Admin-Token`. |
| FR-2 | **Credential issuance.** The issuer creates a credential for a holder DID with synthetic claims, signs it, anchors its hash on-chain as Active and returns a one-time claim code (valid 15 minutes). | Backend tests: hash is deterministic, signature recovers the issuer address. Contract tests: trusted issuer anchors; untrusted account reverts. E2E: issue from the Issuer page. |
| FR-3 | **Credential claim.** The wallet redeems the claim code once. The server then deletes its copy of the credential. | Tests: claim works once, then fails; expired code fails. |
| FR-4 | **Wallet display.** The wallet creates its own key and DID on first visit, lists stored credentials as cards, shows details, and can delete the wallet. | E2E (Playwright): DID shown, credential card visible after claim. |
| FR-5 | **Presentation with consent.** The holder enters a verifier request ID, sees who is asking and exactly which claims will be shared, and must click "Share" before anything is sent. The presentation is signed with the holder key over the verifier's nonce. | E2E: consent screen lists requested claims; nothing is sent before the click. |
| FR-6 | **Verification.** The verifier creates a request (claims + one-time nonce, valid 5 minutes) and checks a presentation in a fixed order, stopping at the first failure. It returns access granted/denied, a reason code, a plain message, a per-check list and only the requested claims. | `test_verification.py` and `test_matrix.py`: one test per reason code. |
| FR-7 | **Revocation.** The issuer that anchored a credential (or the owner) can revoke it on-chain; afterwards verification returns `REVOKED`. | Contract tests (own issuer, other issuer reverts, owner can). Matrix T4. |
| FR-8 | **Credential-only check.** A paste-in box checks a bare credential (no holder proof), clearly labelled "credential check only — access needs a full presentation". | Tests for tampered, fake and revoked cases through this endpoint. |
| FR-9 | **Activity view (optional).** A page lists on-chain events (issuer registered/deactivated, credential issued/revoked) showing only addresses, hashes and transaction hashes. | E2E: activity page shows the issue and revoke events; PII scan finds no personal data. |

## Non-functional requirements

| ID | Requirement | How we will test it |
| --- | --- | --- |
| NFR-1 | **Privacy (on-chain).** No names, student IDs, programmes or full credentials on-chain or in events. The only string in the contract is the issuer organisation name. | ABI privacy test (only `registerIssuer` takes a string). `scripts/pii-scan.ts` scans every block, transaction input and log. |
| NFR-2 | **Privacy (off-chain).** Logs and the audit table contain no personal data, only event, result, reason code and a 10-character hash prefix. The verifier returns only the requested claims. | PII scan over logs and `audit_log`. Test: response `disclosed` keys equal the requested claims. |
| NFR-3 | **Key separation.** Issuer and admin keys live only in `backend/.env`. The holder key lives only in the browser. | `git grep` for key-shaped strings; check `static/` and `templates/` contain no private key. |
| NFR-4 | **Access control.** Admin and issuer API routes require their token; contract writes are restricted (owner / issuing issuer). | API tests for missing/wrong token (401). Contract unauthorized tests. |
| NFR-5 | **Fail closed.** Any chain, database or unexpected error results in "denied" with `CHAIN_UNAVAILABLE` or `INTERNAL_ERROR`. | Matrix T15: stop the chain during verification and expect denial. |
| NFR-6 | **Web security.** Strict Content-Security-Policy (no inline scripts, no CDN), credential values rendered with `textContent`, Flask bound to `127.0.0.1`, debug off for the demo, generic error responses with no stack traces. | Header test; grep for `innerHTML` in `static/`; matrix T14 (malformed and oversized input). |
| NFR-7 | **Understandable errors.** Every reason code has a one-sentence plain-language message shown in the UI. | Test that each code in the catalogue has a message; E2E screenshot of a denial. |
| NFR-8 | **Usability.** The full demo (register → issue → claim → present → revoke → deny) can be done from the four pages in under 5 minutes, and `scripts/dev-up.ps1` brings everything up with one command. | Demo run-through; Playwright end-to-end script. |
| NFR-9 | **Reliability.** Contract transactions from the backend are sent through a lock so nonces never collide; a chain restart is recovered by re-running `dev-up.ps1`. | Concurrency covered by the lock; dev-up tested from a fresh chain. |
| NFR-10 | **Honesty.** Docs and UI do not claim protection against phishing, malware, social engineering or stolen keys, or that the chain proves claims are true. | Review of `docs/security-and-limitations.md` and the report. |
