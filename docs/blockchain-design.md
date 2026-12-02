# Blockchain design: participants, permissions, network type, validation and consensus

**In plain language:** this page answers three questions. *Who* takes part and what each party is allowed to do. *What kind* of blockchain we use and would recommend (public, private or consortium). And *how* a transaction is checked and agreed on before it becomes part of the chain.

Citations [S18]–[S24] are listed at the end; [S1]–[S17] refer to `docs/research-notes.md`. Sentences marked *(our inference)* are the team's reasoning. Sentences marked *(observed)* were measured on the running prototype (`docs/sample-transaction-flow.md`, `docs/test-report.md`).

---

## 1. Network participants

| Participant | In the demo | Blockchain account? | Sends transactions? | What they do |
| --- | --- | --- | --- | --- |
| **Admin** (registry owner) | Contract owner (local account #0) | Yes | Yes | Decides which universities are trusted: registers and deactivates issuers. |
| **Issuer** | "Demo University" (local account #1) | Yes | Yes | Signs credentials off-chain; anchors their hashes on-chain; revokes them. |
| **Holder** | Student wallet in the browser | A key pair and a DID, but **no on-chain activity** | **No** | Stores the credential and signs presentations off-chain. Pays nothing and never touches the chain directly. |
| **Verifier** | "Demo Library" | No | **No** (read-only calls) | Reads issuer trust and credential status with free view calls, and decides access. |
| **Node operator** | One Hardhat node on the demo PC | — | — | Runs the chain. In a real network, each consortium member would run a validator node (section 3). |
| **Public observer** | Anyone who can read the chain | No | No | Can see addresses, hashes, events and timestamps, never personal data. |

Only the admin and issuers ever pay for or sign blockchain transactions. Students and services use the chain without accounts or fees. *(our inference from the design; confirmed by the sample flow, where only the issuer's address appears as a transaction signer)*

## 2. Permissions

Permissions are enforced in **two layers**.

### 2.1 On-chain, by the smart contract (who may change the registry)

| Contract function | Admin (owner) | Trusted issuer | Deactivated issuer | Anyone else |
| --- | --- | --- | --- | --- |
| `registerIssuer(address, name)` | ✅ | ❌ `OwnableUnauthorizedAccount` | ❌ | ❌ |
| `deactivateIssuer(address)` | ✅ | ❌ | ❌ | ❌ |
| `issueCredential(hash)` | ❌ unless also a trusted issuer | ✅ | ❌ `NotTrustedIssuer` | ❌ `NotTrustedIssuer` |
| `revokeCredential(hash)` | ✅ any credential | ✅ only its own | ✅ only its own | ❌ `NotCredentialIssuer` |
| `isTrustedIssuer`, `getIssuer`, `getCredentialStatus` (read) | ✅ | ✅ | ✅ | ✅ free, no transaction |

Every ✅ and ❌ is covered by a contract test with the exact error (`docs/evidence/contract-tests.txt`), and T5/T6 repeat the unauthorized cases through the backend (`docs/test-report.md`). In the sample run, a stranger's revoke attempt was rejected with `NotCredentialIssuer` and the status stayed Active *(observed)*.

### 2.2 Off-chain, by the backend API

| Action | Local mode | Public demo mode |
| --- | --- | --- |
| Register / deactivate issuers | `X-Admin-Token` required | Disabled |
| Issue / revoke / list credentials | `X-Issuer-Token` required | Open, but each browser sees and revokes only its own credentials; rate-limited |
| Claim a credential | One-time claim code (15 min) | Same |
| Request and verify presentations | Open | Open, rate-limited |

### 2.3 Network-level permissions (who may run nodes and send transactions)

The prototype has none: it is a single local node. A consortium network would add them. Hyperledger Besu, for example, supports permissioning "allowing only specified nodes and accounts to access the network" [S22], so that only member universities' nodes join and only their accounts send transactions *(our inference for this project)*.

## 3. Type of blockchain

### 3.1 What the prototype uses: a private, single-node development chain

The prototype runs on **Hardhat's local network** (chain ID 31337) on one PC. It is private: only the demo machine can reach it, nobody else validates, and transactions cost nothing real. This was chosen for speed, zero cost and safety during development; the project guide allows "Ganache or another local EVM chain" (PROJECT_GUIDE §3). The hosted public demo uses the same kind of private chain inside its server (`docs/deploy.md`).

This proves the **design** (contract rules, data placement, verification). It does **not** demonstrate decentralised consensus between independent parties (section 4.3).

### 3.2 Public vs private vs consortium for this use case

| | Public (e.g. Ethereum) | Private (one organisation) | Consortium (permissioned, several organisations) |
| --- | --- | --- | --- |
| Who validates blocks | Anyone who stakes (PoS) [S19] | The single owner | A known set of member organisations (PoA, e.g. QBFT) [S20], [S21] |
| Who can read | Everyone | The owner (and whoever it allows) | Members; read access can be given to verifiers |
| Cost per issue/revoke | Real transaction fees | None | Low (members run the nodes) |
| Trust model | No trusted party for ordering | Must trust the owner completely | Trust spread across members; a two-thirds majority is needed to produce blocks [S21] |
| Privacy of hashes/timing | Permanently public | Private | Visible to members only |
| Fit for university credentials | Works (only hashes on-chain), but fees and public correlation | Little gain over a normal database | **Good fit**: universities and an accreditation body run validators; libraries and employers read |

Cells without a citation are our inference.

**Recommendation for a real deployment:** a **consortium (permissioned) EVM network**, for example universities plus a national accreditation body running validator nodes with a PoA protocol such as QBFT, and read-only access for verifiers. *(our inference)* Reasons:
- **Trust matches reality.** Universities already know each other and an accreditation body exists. PoA protocols "work when participants know each other and there is a level of trust between them … for example, in a permissioned consortium network" [S21].
- **Governance maps naturally.** "The existing nodes in the validator pool vote to add nodes to or remove nodes from the pool" [S21]. That mirrors adding a new university, and replaces our single admin key (a listed limitation).
- **No fees and less public correlation** than a public chain, while no single university controls the record.

A public chain stays a valid alternative because only hashes are stored. The contract uses no chain-specific features, so the same Solidity code could be deployed to either *(our inference)*.

## 4. Transaction validation and consensus

### 4.1 Two different kinds of "validation"

1. **Blockchain transaction validation:** checking a transaction that *changes* the registry (register issuer, issue, revoke) before it is accepted into a block (4.2).
2. **Credential verification:** the verifier's seven checks on a presented credential (format, dates, signature, trusted issuer, on-chain status, holder proof and nonce). This happens off-chain and only *reads* the chain, so it needs no transaction and no consensus round (`docs/architecture.md`, sequence diagram).

### 4.2 How a registry transaction is validated, step by step (example: issuing)

| Step | What happens | Where it shows |
| --- | --- | --- |
| 1. Build | The backend builds a transaction to the contract whose input is the function `issueCredential` plus the 32-byte hash, with the issuer's next **nonce**, a **gas limit** and the chain ID. A nonce is "a sequentially incrementing counter which indicates the transaction number from the account" [S9]. | Sample flow: input is 36 bytes (4-byte selector + 32-byte hash) *(observed)* |
| 2. Sign | The issuer key signs it; the signature "is generated when the sender's private key signs the transaction" [S9]. Our backend signs through one lock so two requests never reuse a nonce. | `backend/app/chain.py` |
| 3. Node checks validity | The node checks the signature (which identifies the sender), the nonce and that the sender can pay for gas. On Ethereum the transaction "is submitted to an Ethereum execution client which verifies its validity" [S19]. | General Ethereum behaviour *(our inference; not separately tested)* |
| 4. Contract rules | The EVM runs the contract: is the caller a trusted issuer, is the hash non-zero and new? If a rule fails, the contract **reverts** with a named error and the registry does not change. | Contract tests; T5/T6; sample flow step 6 *(observed)* |
| 5. Included in a block | The accepted transaction is added to a block, and the `CredentialIssued` event is recorded. | Sample flow: issued in block 8, revoked in block 9 *(observed)* |
| 6. Confirmed | The backend waits for the receipt and treats anything but `status = 1` as a failure. | `chain.py` |

### 4.3 Consensus: how the network agrees on the next block

A consensus mechanism is "the entire stack of protocols, incentives and ideas that allow a network of nodes to agree on the state of a blockchain" [S18].

- **In our prototype: no multi-party consensus.** Hardhat's network has *automine* enabled by default ("`auto`: a boolean used to enable automine. Default value: `true`" [S23]), so it can "automine blocks, immediately upon receiving each transaction" [S24]. One node, run by us, decides alone. That matches the sample run, where each transaction got its own block straight away *(observed)*. It is ideal for testing and says nothing about decentralisation.
- **On public Ethereum: proof-of-stake.** Ethereum "uses a proof-of-stake-based consensus mechanism" [S18]. Validators "deposit 32 ETH" [S19], one "is randomly selected to be a block proposer in every slot" [S19] (slots are 12 seconds), others send attestations (votes), and a checkpoint is finalized once it "attracts votes representing at least two-thirds of the total staked ETH" [S19].
- **On a consortium network: proof-of-authority.** PoA "is mostly used by private chains, testnets, and local development networks" [S20], and its validators are known in advance. Besu "implements the QBFT and IBFT 2.0 proof of authority (PoA) consensus protocols" [S21]. These have "immediate finality; there are no forks" [S21], need "a minimum of four validators" to be Byzantine fault tolerant [S21], and need at least two-thirds of validators online to create blocks [S21]. For four universities this means the network keeps working, and stays honest, even if one of them fails or misbehaves *(our inference from [S21])*.

| | Prototype (Hardhat) | Public Ethereum | Consortium (Besu QBFT) |
| --- | --- | --- | --- |
| Mechanism | Automine, single node | Proof-of-stake | Proof-of-authority (QBFT / IBFT 2.0) |
| Who produces blocks | Our one node | A randomly selected staked validator per slot | Known member validators |
| Finality | Immediate (single node) | Once ≥ 2/3 of stake votes | Immediate, no forks |
| Purpose here | Development and testing | Possible production option | Recommended production option |

### 4.4 Smart contract functionality (summary)

`IdentityRegistry.sol` is a trusted-issuer registry plus a credential-status registry. Owner-only issuer management uses OpenZeppelin `Ownable` [S17]. Anchoring is for trusted issuers only, and revocation for the anchoring issuer or the owner. It has named errors for every rejected input and events for every change, and it stores no personal data; the only string in the ABI is the organisation name, which a test enforces. The full function list, permissions and storage review are in `docs/contract-notes.md`.

---

## Sources (opened 2026-12-02)

| ID | Source | URL |
| --- | --- | --- |
| S18 | ethereum.org, "Consensus mechanisms" | https://ethereum.org/en/developers/docs/consensus-mechanisms/ |
| S19 | ethereum.org, "Proof-of-stake (PoS)" | https://ethereum.org/en/developers/docs/consensus-mechanisms/pos/ |
| S20 | ethereum.org, "Proof-of-authority (PoA)" | https://ethereum.org/en/developers/docs/consensus-mechanisms/poa/ |
| S21 | Besu documentation, "Proof of authority consensus" | https://docs.besu-eth.org/private-networks/concepts/poa |
| S22 | Besu documentation, "Permissioning" | https://docs.besu-eth.org/private-networks/concepts/permissioning |
| S23 | Hardhat 3 documentation, "Configuration" (simulated network `mining.auto`) | https://hardhat.org/docs/reference/configuration |
| S24 | Hardhat documentation (v2), "Mining Modes" | https://v2.hardhat.org/hardhat-network/docs/explanation/mining-modes |
| S9 | ethereum.org, "Transactions" (see research notes) | https://ethereum.org/en/developers/docs/transactions/ |
| S17 | OpenZeppelin, "Access Control" (see research notes) | https://docs.openzeppelin.com/contracts/5.x/access-control |

Notes: ethereum.org calls Clique the standard PoA implementation [S20], while Besu says it "no longer supports the Clique consensus protocol" [S21]. The two pages describe different things, so this report names QBFT for Besu. S24 is the Hardhat 2 page; S23 confirms the same default for Hardhat 3.
