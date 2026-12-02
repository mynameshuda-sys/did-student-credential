# Q&A preparation

Short, honest answers. Where a claim depends on a test, the test ID is given (see `docs/test-report.md`).

**What does the blockchain add here?**
A shared, tamper-evident record that no single party can quietly edit. It holds two things: which issuers are trusted, and whether each credential is still active. Any verifier can check both without asking the university, and the university cannot secretly backdate or erase a revocation.

**What stays off-chain, and why?**
The credential itself (student ID, programme, enrolment status, the holder's DID), all private keys, claim codes, nonces and the audit log. A public chain is permanent and readable by anyone, so personal data must never go there. The prototype stores only a 32-byte hash, a status and timestamps (T8 and the PII scan check this).

**Why not store the credential on-chain?**
It would make the student's data public forever. It could not be deleted, and anyone could read and correlate it. The hash is enough to prove that exactly this credential was issued and is still active.

**What stops someone using a copied credential?**
Holder binding. The verifier sends a one-time nonce, and the wallet must sign it with the key that matches the DID inside the credential. A copied file without the key fails with `HOLDER_MISMATCH` (T12), and a replayed presentation fails with `REQUEST_REPLAYED` (T11).

**What does NOT stop theft?**
If the student's key itself is stolen (malware, an unlocked shared PC, a malicious browser extension), the thief can present as the student. Phishing and social engineering are not prevented either; a fake site could still trick a student into sharing.

**What happens if the student loses the key?**
They lose their identity and credentials in this prototype; there is no recovery. The university would have to issue a new credential to a new DID. Real wallets use seed-phrase backups or social recovery; we list this as a limitation.

**Who decides which issuers are trusted?**
The contract owner (one admin key). That is a governance weak point: a real system would need multi-party control, published policies and key rotation.

**Does a valid result prove the student is really enrolled?**
No. It proves a trusted issuer signed the credential and has not revoked it. The truth of the claims depends on the issuer's own processes; the W3C VC spec says the same.

**What if the university's key leaks?**
The admin can deactivate that issuer on-chain, and every credential it signed is then rejected as `UNTRUSTED_ISSUER` (T10). Credentials accepted before that are not undone, and the prototype has no key rotation.

**What if the blockchain is down?**
Verification fails closed: access is denied with `CHAIN_UNAVAILABLE` (T15).

**Why EIP-191 signatures instead of W3C Data Integrity / JWT?**
To keep the prototype small and to use well-established libraries (eth-account, ethers). The signer's address links directly to the on-chain issuer registry. It is a disclosed simplification; other VC tools won't verify these credentials as-is.

**Why canonical JSON (RFC 8785)?**
The same JSON can be written with keys in any order and with different spacing. Signer and verifier must hash exactly the same bytes, and JCS defines one canonical form.

**Does the verifier see more than it asked for?**
It *receives* the whole credential (no selective disclosure), but the backend returns, shows and logs only the requested claims. A real system would use selective disclosure so the extra claims are never sent.

**Can someone learn anything from the chain?**
Addresses, hashes and timing. Hashes cannot be reversed, because each credential contains a random UUID, but if someone has the credential they can link it to its on-chain issue/revoke times.

**Why Hardhat and not Ganache?**
Consensys announced in September 2023 that Ganache was being sunset and archived; the guide allows "another local EVM chain".

**What did testing show?**
Read the numbers from `docs/test-report.md` (generated from real output): contract tests, the T1–T15 matrix, backend and browser tests, the PII scan and the secret scan.
