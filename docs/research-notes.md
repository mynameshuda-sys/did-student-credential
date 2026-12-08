# Research notes: decentralized digital identity

These notes explain the ideas behind the project in plain language first, then give the detail. Each factual claim cites a source from the list at the end, shown as [S1], [S2] and so on. Anything not confirmed in a source that was actually opened is marked **[unverified]**. Sentences marked *(our inference)* are reasoning by the project team, not a quote of any source.

---

## 1. Digital identity

**The idea.** Online, nobody can see your face. A service knows "you" only through data: a username, an email address, a student number, a set of credentials. That data *is* your identity as far as the service is concerned.

**The detail.**
- NIST defines digital identity as "the unique representation of a subject engaged in an online transaction" [S1, §2].
- NIST separates two steps that people often mix up [S1, §2]:
  - **Identity proofing** "establishes that a subject is who they claim to be". This is the one-off check, for example when a university enrols a student.
  - **Authentication** "establishes that a subject attempting to access a digital service is in control of the technologies used to authenticate". This is the repeated check, for example logging in.
- After proofing succeeds, NIST calls the person a **subscriber** [S1, §4.1].
- NIST also describes a **relying party**: a service that relies on someone else's credentials. *(Only seen in a summary of the page, so treat as [unverified] wording.)*

*Note:* the version of SP 800-63-3 we opened states it has been superseded by SP 800-63-4 as of 1 August 2025 [S1]. The definitions above are quoted from 800-63-3.

## 2. Identity theft

**The idea.** If someone else gets hold of the data that represents you, they can act as you.

**The detail.**
- The US Federal Trade Commission (FTC) defines identity theft as "when someone uses your personal or financial information without your permission" [S2].
- The FTC's examples include using your credit cards, opening new credit cards in your name, stealing your tax refund, getting a job or medical care, and pretending to be you if they are arrested [S2].
- Warning signs it lists include charges you did not make and accounts in your name that you do not recognise [S2].
- **Phishing** is one common route to stolen identity data. CISA describes it as criminals trying "to get us to open harmful links, emails or attachments", usually by email, text, social media message or phone call [S3]. One of the signs it lists is a request to send personal and financial information [S3].

## 3. How centralized identity systems fail

**The idea.** In a typical system, one organisation keeps everyone's identity records in one big database. That is convenient, but it puts all the eggs in one basket.

**The detail.**
- **Large breaches.** In September 2017 Equifax announced a breach that "exposed the personal information of 147 million people" [S4]. The settlement with the FTC, the Consumer Financial Protection Bureau and 50 US states and territories included up to $425 million to help affected people [S4].
- **Honeypots.** A database holding many people's identity data is an attractive single target. One successful attack exposes everyone at once. *(our inference from [S4])*
- **Single point of failure.** If the central provider is down, compromised or shuts the account, the person cannot prove who they are anywhere that relies on it. *(our inference; we tried to open a NIST glossary definition of "single point of failure" but the page returned "not found", so no formal definition is quoted here.)*
- **Control sits with the provider.** The organisation, not the person, decides what is stored, who sees it and whether the account continues to exist. *(our inference)*
- The W3C DID specification states its design goal in contrast to this: DIDs "have been designed so that they may be decoupled from centralized registries, identity providers, and certificate authorities" [S5, Abstract].

## 4. Blockchain basics

**The idea.** A blockchain is a shared notebook. Many computers keep identical copies, every new page refers back to the page before it, and the computers must agree before a new page is added. That makes it very hard for any one party to quietly change the past.

**The detail.**
- "A blockchain is a public database that is updated and shared across many computers in a network" [S6].
- Each block "cryptographically references its parent", which is what forms the chain [S6].
- "Every computer in the network must agree upon each new block and the chain as a whole", which requires a **consensus mechanism** [S6].
- Ethereum is "a blockchain with a computer embedded in it", the Ethereum Virtual Machine (EVM) [S6].
- A **smart contract** "is simply a program that runs on the Ethereum blockchain", made of code (functions) and data (state) living at an address [S7]. Contract state values "get stored permanently on the blockchain" [S8].
- "Smart contracts cannot be deleted by default, and interactions with them are irreversible" [S7]. Smart contracts "are public on Ethereum" [S7].
- **Transactions** "are cryptographically signed instructions from accounts" [S9]. They are broadcast to the whole network, require a fee and must be included in a validated block [S9].
- **Events** let a contract "communicate with your frontend or other subscribing applications", and they are recorded as logs [S8].

**Why this matters for privacy.** Because the blockchain is a public database [S6] whose contract data is stored permanently [S8] and cannot be deleted [S7], anything written there should be treated as public forever. *(our inference)* So personal data must never go on-chain. W3C says the same for DID documents: it "is critical that those DID documents contain no personal data" [S5, §10.1].

**Our local chain.** The prototype runs on Hardhat's local development network, not a public one. The guide suggests Ganache, but Consensys announced on 21 September 2023 that Truffle and Ganache would be sunset and remain available "as public archives" [S10].

## 5. Keys, accounts and digital signatures

**The idea.** A key pair is like a stamp and a way of checking the stamp. The private key is the stamp, which only you hold. The public key, or the address made from it, lets anyone check that a stamp mark really came from you. If the document is changed after stamping, the check fails.

**The detail.**
- An Ethereum account "is made up of a pair of cryptographic keys: public and private" [S11].
- The address is made by "taking the last 20 bytes of the Keccak-256 hash of the public key" [S11].
- "It is vital to keep your private keys safe" [S11]. Whoever holds the private key controls the account [S11].
- A **digital signature** "provides a mechanism for verifying origin authentication, data integrity, and signatory non-repudiation" [S12].
- NIST also notes digital signatures provide "authenticity protection, integrity protection, and non-repudiation support but not confidentiality or replay attack protection" [S12]. This is why our design adds a one-time nonce: the signature alone does not stop someone replaying an old message. *(our inference)*
- **EIP-191** is the Ethereum standard for signing data that is not a transaction. Signed data starts with the byte `0x19`. That byte is not valid RLP, so a signed message can never be mistaken for a transaction [S13]. The "personal sign" version prefixes the message with `"\x19Ethereum Signed Message:\n"` and the message length [S13].
- **Canonical JSON (RFC 8785).** The same JSON can be written many ways: different key order, different spacing. To sign JSON, both signer and checker must produce exactly the same bytes. The JSON Canonicalization Scheme (JCS) defines one such form for hashing and signing. It sorts properties and removes whitespace [S14].

## 6. Decentralized identifiers (DIDs)

**The idea.** A DID is an identifier you create and control yourself, like a username that no company issued and no company can take away. You prove it is yours by signing with the matching private key.

**The detail.**
- A DID is "a URI composed of three parts: the scheme `did:`, a method identifier, and a unique, method-specific identifier" [S5, §1.3]. Example: `did:example:123456789abcdefghi` [S5, §1.1].
- The design "enables the controller of a DID to prove control over it without requiring permission from any other party" [S5, Abstract].
- A **DID document** is "a set of data describing the DID subject, including mechanisms, such as cryptographic public keys" [S5, §2].
- A **DID method** is "a definition of how a specific DID method scheme is implemented" [S5, §2]. Each method (for example `did:ethr`) defines how its DIDs are created and resolved.
- A **DID controller** "is an entity that is authorized to make changes to a DID document" [S5, §5.1.2].
- A **verifiable data registry** is "a system that facilitates the creation, verification, updating, and/or deactivation of decentralized identifiers and DID documents" [S5, §2]. A blockchain can play this role.
- **Privacy.** Using one DID everywhere lets services link your activity. The spec suggests "pairwise DIDs that are unique to each relationship" [S5, §10.2].

*In our prototype* we use strings of the form `did:ethr:0x7a69:<address>`. We do **not** run a DID resolver; the on-chain issuer registry is our source of trust (see `docs/DECISIONS.md`).

## 7. Verifiable credentials (VCs)

**The idea.** A verifiable credential is the digital version of a student card, but with a tamper-evident seal. The university (issuer) writes claims about you and seals them. You (holder) keep the credential and decide when to show it. A service (verifier) checks the seal and whether it trusts the university.

**The detail.**
- A VC is "a tamper-evident credential whose authorship can be cryptographically verified" [S15, §2]. A **claim** is "an assertion made about a subject" [S15, §2].
- The three roles [S15, §2]:
  - **Issuer**: asserts claims about subjects and creates a verifiable credential from them.
  - **Holder**: possesses credentials and generates verifiable presentations from them.
  - **Verifier**: receives credentials, optionally inside a presentation, for processing.
- A **verifiable presentation** is "a tamper-evident presentation of information" created by a holder; it can combine data from several credentials [S15, §2, §3.3].
- The first `@context` entry must be `https://www.w3.org/ns/credentials/v2` [S15, §4.3]. `type` is required [S15, §4.5]. The `id` property is optional [S15, §4.4].
- Other properties: `issuer`, `credentialSubject`, `validFrom`, `validUntil`, `credentialStatus`. The rules for these are **[unverified]**: we saw them only in a summary of §4.7–§4.10, not verbatim.
- A conforming credential must be secured by at least one securing mechanism, such as Data Integrity proofs or JOSE/COSE [S15, §1.3, §3.2]. *Our prototype uses a simpler EIP-191 signature instead; this is a disclosed simplification (see `docs/scope.md`).*
- **Important limit:** "Verifiability of a credential does not imply the truth of claims encoded therein" [S15, §1.1]. How verifiers decide which issuers to trust "is out of scope" for the specification [S15, §5.1].
- **Privacy.** "Identifiers of any kind increase correlatability" [S15, §4.4]. **Selective disclosure** is "the ability of a holder to make fine-grained decisions about what information to share" [S15, §2]. Our prototype does not implement it.

**DID versus VC in two sentences.** A DID is an *identifier*: a name the holder controls and can prove control of with a key. A verifiable credential is a *signed statement* by an issuer about that identifier ("this DID belongs to an enrolled student"), so a DID says *who* and a VC says *what someone trusted says about them*.

## 8. Wallets

**The idea.** A wallet is an app that keeps your keys and lets you use them. In an identity system it also stores your credentials. Lose the wallet with no backup and you lose your identity.

**The detail.**
- "Ethereum wallets are applications that give you control over your account" [S16].
- "Wallet providers don't have custody of your funds" and "You are responsible for keeping your keys safe and secure" [S16].
- Wallets often give a seed phrase to write down, and ethereum.org says "This is the only way you'll be able to recover your wallet" [S16]. It also warns that "transactions can't be reversed and wallets can't be easily recovered" [S16].

*In our prototype* the wallet is a browser page that keeps the holder key and credentials in `localStorage`, unencrypted, with no recovery. This is a disclosed demo limitation (see `docs/scope.md`).

## 9. Access control on smart contracts

- OpenZeppelin's `Ownable` gives a contract a single owner, an `onlyOwner` modifier to restrict functions, and `transferOwnership` / `renounceOwnership`. In v5 the initial owner is passed to the constructor, `Ownable(initialOwner)` [S17].

---

## Sources

All pages opened on **2026-12-02**.

| ID | Source | URL |
| --- | --- | --- |
| S1 | NIST SP 800-63-3, Digital Identity Guidelines (June 2017, updated 03-02-2020; superseded by 800-63-4) | https://pages.nist.gov/800-63-3/sp800-63-3.html |
| S2 | FTC Consumer Advice, "What To Know About Identity Theft" (Sept 2024) | https://consumer.ftc.gov/articles/what-know-about-identity-theft |
| S3 | CISA, "Recognize and Report Phishing" (archived content) | https://www.cisa.gov/secure-our-world/recognize-and-report-phishing |
| S4 | FTC, "Equifax Data Breach Settlement" | https://www.ftc.gov/enforcement/refunds/equifax-data-breach-settlement |
| S5 | W3C, Decentralized Identifiers (DIDs) v1.0, Recommendation 19 July 2022 | https://www.w3.org/TR/did-core/ |
| S6 | ethereum.org, "Technical intro to Ethereum" | https://ethereum.org/en/developers/docs/intro-to-ethereum/ |
| S7 | ethereum.org, "Introduction to smart contracts" | https://ethereum.org/en/developers/docs/smart-contracts/ |
| S8 | ethereum.org, "Anatomy of smart contracts" | https://ethereum.org/en/developers/docs/smart-contracts/anatomy/ |
| S9 | ethereum.org, "Transactions" | https://ethereum.org/en/developers/docs/transactions/ |
| S10 | Consensys, "Consensys Announces the Sunset of Truffle and Ganache and New Hardhat Partnership" (21 Sept 2023) | https://consensys.com/blog/consensys-announces-the-sunset-of-truffle-and-ganache-and-new-hardhat |
| S11 | ethereum.org, "Ethereum accounts" | https://ethereum.org/en/developers/docs/accounts/ |
| S12 | NIST CSRC Glossary, "digital signature" | https://csrc.nist.gov/glossary/term/digital_signature |
| S13 | ERC-191 / EIP-191, Signed Data Standard (Final) | https://eips.ethereum.org/EIPS/eip-191 |
| S14 | RFC 8785, JSON Canonicalization Scheme (JCS), June 2020, Informational | https://www.rfc-editor.org/rfc/rfc8785 |
| S15 | W3C, Verifiable Credentials Data Model v2.0, Recommendation 15 May 2025 | https://www.w3.org/TR/vc-data-model-2.0/ |
| S16 | ethereum.org, "Ethereum wallets explained" | https://ethereum.org/en/wallets/ |
| S17 | OpenZeppelin Contracts 5.x, "Access Control" | https://docs.openzeppelin.com/contracts/5.x/access-control |

Tried but failed to load (not cited): https://csrc.nist.gov/glossary/term/single_point_of_failure (404), https://www.cisa.gov/topics/cyber-threats-and-advisories/phishing (404).

