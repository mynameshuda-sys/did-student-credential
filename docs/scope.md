# Project scope

## In plain language

We are building a small demo, not a product. A pretend university gives a pretend student a signed digital student card. The student keeps it in a browser wallet. A pretend library checks the card before letting the student in. A local test blockchain keeps only a list of trusted universities and whether each card is still valid. All people and data in the demo are made up.

## The scenario

| Role | In the demo | What they do |
| --- | --- | --- |
| Admin | Owner of the smart contract | Registers "Demo University" as a trusted issuer; can deactivate it. |
| Issuer | "Demo University" | Creates a student credential (synthetic data, e.g. student ID `DEMO-0001`), signs it, records its hash on-chain as Active, gives the student a one-time claim code, and can revoke it later. |
| Holder | Student wallet in the browser | Creates its own key and DID, claims the credential, stores it, and presents it only after an explicit "Share" click. |
| Verifier | "Demo Library" | Asks for specific claims with a one-time nonce, checks the presentation, and grants or denies access with a plain-language reason. |

The question the verifier answers: **"Is this person a currently enrolled student of a university we trust?"**

## What the prototype demonstrates

1. A trusted issuer can be registered on-chain, and only the contract owner can do it.
2. The issuer signs a credential shaped like a W3C Verifiable Credential (JSON) and anchors only its hash on-chain.
3. The student wallet creates its own key and DID, claims the credential once, and stores it locally.
4. The verifier checks, in order: format, validity dates, issuer signature, issuer trusted on-chain, credential Active on-chain, holder proof and nonce.
5. A valid presentation is **granted**. Tampered, untrusted, revoked, expired, replayed or wrong-holder presentations are **denied**, each with a clear reason.
6. Unauthorized contract actions (registering issuers, revoking someone else's credential) are blocked.
7. No personal data appears on-chain, in events or in logs; an automated scan checks this.

## What it deliberately does NOT do

These are disclosed simplifications, stated in the final report.

- **Signature format.** It uses an EIP-191 signature over canonical JSON (RFC 8785), not W3C Data Integrity or VC-JWT proofs. A production system would use a standard proof suite.
- **No selective disclosure.** The verifier receives the whole signed credential. The backend discloses and logs only the claims it asked for.
- **One server plays several parts.** One Flask app plays issuer, wallet-claim service and verifier. Real deployments would be separate services run by separate organisations.
- **Simple access control.** Static API tokens guard admin and issuer actions. Real deployments need proper authentication and governance.
- **No key protection or recovery.** The wallet keeps its key in browser `localStorage`, unencrypted. Losing the browser data means losing the identity.
- **No DID resolver.** DIDs are `did:ethr:0x7a69:<address>` strings. The on-chain issuer registry is the trust source.
- **Local chain only.** It is never deployed to a public network, and only test keys are used.
- **No defence against phishing, malware, social engineering or stolen private keys.** It does not claim these are prevented.
- **No proof that claims are true.** The blockchain shows that a trusted issuer signed and has not revoked the credential. Whether the claims are true depends on the issuer.

## Definition of done

From PROJECT_GUIDE.md section 11.
