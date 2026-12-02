# 5-minute live demo script

Test accounts and synthetic data only. Four browser tabs: **Admin**, **Issuer**, **Wallet**, **Verifier** (plus **Activity**).

## Pre-demo checklist (10 minutes before)

- [ ] **Fresh chain.** Close any old "Hardhat node" window, then run `.\scripts\dev-up.ps1` in PowerShell from the repo root. Wait for "Starting Flask on http://127.0.0.1:5000". A new window runs the chain; keep both open.
- [ ] **Health.** Open http://127.0.0.1:5000. "System status" must say *connected (chain ID 31337…)*.
- [ ] **Browser profile.** Use a separate browser profile (or a private window) so the wallet starts empty and no real accounts are involved.
- [ ] **Tokens.** Open `backend\.env` in VS Code (do not show it on the projector). Copy `ADMIN_API_TOKEN` into the Admin page and `ISSUER_API_TOKEN` into the Issuer page.
- [ ] **Tabs.** Open the Admin, Issuer, Wallet, Verifier and Activity tabs, in that order.
- [ ] **Backups.** Have `docs/evidence/ui/*.png` and the video in `docs/evidence/demo-video/` ready in case anything breaks.
- [ ] Test run once end to end. Then restart from a fresh chain (close the node window, run `dev-up.ps1` again) so the audience sees block 0 onwards.

## The demo

| Time | Step | Do | Say | If it breaks |
| --- | --- | --- | --- | --- |
| 0:00 | Intro | Show the home page | "A student ID the student controls. The university signs, the student holds, the library verifies. The blockchain only keeps a list of trusted universities and an active/revoked stamp per credential." | — |
| 0:30 | 1. Register issuer | **Admin** → token pasted → the issuer address is pre-filled → *Register issuer* | "Only the contract owner can add a trusted university. Our tests show any other account is rejected." (If `dev-up` already seeded it, show the list instead: Demo University, *trusted*.) | "ALREADY_REGISTERED" means seeding already did it; just show the list. "CHAIN_UNAVAILABLE": the node window was closed; re-run `dev-up.ps1`. |
| 1:00 | 2. Wallet identity | **Wallet** → point at the DID and the yellow banner → *Copy DID* | "The wallet made its own key in this browser. That DID is the student's identifier; the key never leaves the browser. The banner is honest: this demo stores it unencrypted, with no recovery." | Clipboard blocked: select the DID text and copy by hand. |
| 1:30 | 3. Issue | **Issuer** → paste the DID → keep `DEMO-0001`, programme, *enrolled* → *Sign, anchor and create claim code* | "The university signs the credential with its key on the server and records only its hash on-chain. The student gets a one-time code." | "Missing or wrong X-Issuer-Token": re-paste the token. "ISSUER_NOT_TRUSTED": do step 1 first. |
| 2:00 | 4. Claim | **Wallet** → paste the claim code → *Claim* → open *Details* | "The credential is now only in the wallet. The server deleted its copy. Using the same code again fails." | "OFFER_EXPIRED" after 15 minutes: issue again. |
| 2:30 | 5. Present → granted | **Verifier** → *Create request* (enrolment status + institution) → copy the request ID → **Wallet** → paste → *Load request* → show the consent screen → *Share* → **Verifier** | "The wallet shows exactly what will be shared and waits for my click. It signs the library's one-time nonce with the student's key. The library checks the format, dates, signature, trusted issuer, on-chain status and holder proof. ACCESS GRANTED, and it shows only the two claims it asked for." | Verifier still says "waiting": click *Create request* again and repeat. "REQUEST_EXPIRED": requests last 5 minutes. |
| 3:15 | 6. Revoke | **Issuer** → *Revoke* on the credential | "The university revokes it. That is one on-chain transaction; here is its hash." | "NOT_ACTIVE": it was already revoked; continue. |
| 3:35 | 7. Present again → denied | **Verifier** → *Create request* → **Wallet** → load + *Share* → **Verifier** | "Same student, same credential, but now ACCESS DENIED: REVOKED, with a plain-language reason. Any blockchain error would also deny. We fail closed." | Show `ui/T4-revoked-denied.png`. |
| 4:05 | 8. Tampered credential | **Wallet** → *Details* → copy the JSON → **Verifier** paste box → change `"enrolled"` to `"graduated"` → *Check credential* | "One word changed, so the hash changes and the university's signature no longer matches: BAD_SIGNATURE. Note this box is a credential check only. It never grants access." | Show `ui/T2-tampered-bad-signature.png`. |
| 4:30 | 9. What is on-chain | **Activity** tab | "This is everything the blockchain knows: addresses, hashes, transaction hashes and the university's name. No student name, ID or programme. Our PII scan checks every block and log for that." | Show `docs/evidence/pii-scan.txt`. |
| 4:50 | Close | — | "What it does not do: it doesn't stop phishing or stolen keys, there is no key recovery, and the chain doesn't prove the claims are true. It proves who signed them and that they weren't revoked." | — |

## Explaining "why only a hash on-chain" (one sentence)

The chain is public and permanent, so we store only a fingerprint that proves *this exact credential* was issued and is still active, while the personal data stays with the student.

## Automated rehearsal

`.\.venv\Scripts\python.exe scripts\run_demo.py --slow-mo 600` plays steps 1–9 by itself in Chrome against the running stack. It saves screenshots and a video to `docs\evidence\live-demo\`. A verified run on 2026-12-02 from a fresh `dev-up.ps1` passed all 10 steps. It leaves a revoked credential behind, so restart the chain before the real demo.

## If everything breaks

1. Close the Hardhat node window and the Flask window.
2. Run `.\scripts\dev-up.ps1` again. It recreates the chain, redeploys and reseeds.
3. In the browser, the old wallet credential refers to the old chain. Use *Delete wallet*, then repeat from step 2 of the demo.
4. As a last resort, play `docs/evidence/demo-video/demo-run-wallet-issuer-admin.webm` and talk over the screenshots in `docs/evidence/ui/`.
