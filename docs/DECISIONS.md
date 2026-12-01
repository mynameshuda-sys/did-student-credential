# Decisions log

This file records the project's technical decisions and the reason for each.

## Initial decisions (2026-12-02)

| Area | Decision | Why |
| --- | --- | --- |
| Local chain | Hardhat's built-in node (`npx hardhat node`, chain ID 31337) | The guide allows "another local EVM chain". Ganache was sunset and archived in 2023. |
| Contract tooling | Hardhat 3 with the Mocha + Ethers toolbox. Node.js 22.10 or newer | Hardhat 3 is stable, but most online tutorials show Hardhat 2. Follow https://hardhat.org/docs, not remembered snippets. |
| Contract | One contract, `contracts/IdentityRegistry.sol`. Solidity 0.8.x with OpenZeppelin Contracts v5 `Ownable` | Established library, and one contract is easier to explain and test. |
| Backend | Python 3.11+, Flask, web3.py v7, eth-account, `jcs` (RFC 8785), `sqlite3`, pytest | Matches the guide's stack. |
| Frontend | Plain HTML, CSS, JavaScript served by Flask. ethers v6 is vendored (copied into `static/vendor`), with no CDN | Matches the guide. Works offline during the demo. |
| Credential format | JSON shaped like the W3C Verifiable Credentials Data Model 2.0 | Standard shape that is easy to explain. |
| Signing | Canonicalize (RFC 8785), hash with keccak-256, then EIP-191 personal-sign with the issuer's secp256k1 key. The verifier recovers the signer address | Only established libraries, no custom cryptography. Ties trust directly to the on-chain registry. |
| Identifiers | `did:ethr:0x7a69:<address>` strings. No DID resolver; the on-chain registry is the trust source | Keeps scope small. Disclosed in the report. |
| Holder binding | The wallet signs the verifier's one-time nonce with the holder key | A copied credential file alone cannot be replayed. |
| Storage | SQLite for offers, issued-credential index, verifier requests and audit log. The wallet uses browser localStorage | Guide: SQLite for non-sensitive app data only. |

## Project housekeeping (2026-12-02)

| Decision | Why |
| --- | --- |

## Changes

_None yet._
