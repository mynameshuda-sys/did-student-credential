# Glossary

Plain-language definitions of the terms used in this project. Citations [S#] refer to the Sources list in `docs/research-notes.md`. Entries without a citation are the project team's plain explanations of how the term is used in this project.

| # | Term | Plain-language meaning |
| --- | --- | --- |
| 1 | **Digital identity** | The data that represents a person in an online transaction; NIST calls it "the unique representation of a subject engaged in an online transaction" [S1]. |
| 2 | **Identity proofing** | Checking that someone really is who they claim to be, usually once, when they sign up or enrol [S1]. |
| 3 | **Authentication** | Checking, each time, that the person accessing a service controls the login method (password, key, device) [S1]. |
| 4 | **Identity theft** | Someone using your personal or financial information without your permission [S2]. |
| 5 | **Phishing** | Tricking people into opening harmful links, emails or attachments, or handing over information [S3]. |
| 6 | **Data breach** | An incident where data held by an organisation is exposed to people who should not have it; e.g. Equifax, 147 million people [S4]. |
| 7 | **Centralized identity** | One organisation stores identity records and decides who can use them. |
| 8 | **Single point of failure** | One component whose failure or compromise stops or exposes the whole system. |
| 9 | **Blockchain** | "A public database that is updated and shared across many computers in a network", where each block references the previous one [S6]. |
| 10 | **Node** | A computer that keeps a copy of the blockchain and helps check new blocks [S6]. |
| 11 | **Consensus mechanism** | The rules the nodes use to agree on each new block [S6]. |
| 12 | **Smart contract** | A program that runs on the blockchain, with code and stored data at an address [S7]. |
| 13 | **Transaction** | A signed instruction from an account that changes blockchain state, e.g. calling a contract function [S9]. |
| 14 | **Gas** | The measure of computation a transaction uses, which determines its fee [S9]. On our local chain the "money" is fake. |
| 15 | **Event / log** | A record a contract emits during a transaction so apps can see what happened [S8]. |
| 16 | **Private key** | A secret number that controls an account and makes signatures. Whoever has it can act as you, so it must be kept safe [S11]. |
| 17 | **Public key** | The shareable partner of a private key, used to check signatures [S11]. |
| 18 | **Address** | A short public identifier for an Ethereum account: the last 20 bytes of the Keccak-256 hash of the public key [S11]. |
| 19 | **Hash** | A fixed-length "fingerprint" of data. Change one character of the data and the fingerprint changes completely. |
| 20 | **Keccak-256** | The hash function Ethereum uses, for example to make addresses [S11]. We also use it to fingerprint credentials. |
| 21 | **Digital signature** | A cryptographic seal proving who created data and that it was not changed; it does not keep data secret or stop replays [S12]. |
| 22 | **EIP-191** | An Ethereum standard for signing messages (not transactions), with a fixed prefix so a signed message can never be confused with a transaction [S13]. |
| 23 | **Canonicalization (JCS, RFC 8785)** | Rewriting JSON into one exact standard form (sorted keys, no extra spaces) so the same data always produces the same hash [S14]. |
| 24 | **Decentralized identifier (DID)** | An identifier such as `did:example:123…` that its controller can prove control of without anyone else's permission [S5]. |
| 25 | **DID document** | Data describing a DID's subject, such as its public keys [S5]. Our prototype does not use DID documents. |
| 26 | **DID method** | The rules for one family of DIDs, e.g. how `did:ethr` identifiers are created and looked up [S5]. |
| 27 | **Verifiable credential (VC)** | A tamper-evident set of claims whose author can be checked cryptographically, such as a signed digital student card [S15]. |
| 28 | **Claim** | A single statement about a subject, e.g. "enrolment status: enrolled" [S15]. |
| 29 | **Issuer** | The party that makes claims and signs the credential; in our demo, "Demo University" [S15]. |
| 30 | **Holder** | The party that keeps credentials and presents them; in our demo, the student's wallet [S15]. |
| 31 | **Verifier** | The party that receives a credential or presentation and checks it; in our demo, "Demo Library" [S15]. |
| 32 | **Verifiable presentation** | A tamper-evident package the holder creates to show credentials to a verifier [S15]. Ours also contains a signature over the verifier's nonce. |
| 33 | **Verifiable data registry** | A shared system for checking identifiers and related data; our smart contract plays this role for issuers and credential status [S5], [S15]. |
| 34 | **Revocation** | The issuer marking a credential as no longer valid. Our contract stores the status Active or Revoked. |
| 35 | **Trusted issuer registry** | The on-chain list of organisations whose signatures verifiers accept. Only the contract owner can change it. |
| 36 | **Nonce** | A random, one-time value a verifier asks the holder to sign, so an old presentation cannot be replayed. |
| 37 | **Replay attack** | Re-sending a valid message captured earlier to get the same result again. |
| 38 | **Holder binding** | Proof that the person presenting a credential is the one it was issued to, here by signing the nonce with the holder's key. |
| 39 | **Selective disclosure** | Letting the holder share only some claims from a credential [S15]. Not implemented in our prototype. |
| 40 | **Correlation** | Linking someone's separate activities because the same identifier or hash shows up in each [S15]. |
| 41 | **Wallet** | An app that holds your keys (and here, your credentials) and lets you use them [S16]. |
| 42 | **Seed phrase** | A list of words that can regenerate a wallet's keys; often the only way to recover it [S16]. |
| 43 | **Ownable / onlyOwner** | An OpenZeppelin building block that gives a contract one owner and restricts chosen functions to that owner [S17]. |
| 44 | **Hardhat node** | A local, private test blockchain on your PC (chain ID 31337) used for development instead of a public network. |
| 45 | **Fail closed** | If anything goes wrong during a check, the answer is "deny", never "allow". |
| 46 | **PII (personally identifiable information)** | Data that can identify a person, such as name, student number or national ID number. |
