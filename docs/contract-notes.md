# Contract notes: `IdentityRegistry.sol`

**In plain language:** the contract is a public notice board with two lists. The first is the universities we trust. The second is a status stamp (Active or Revoked) for each credential, where the credential is identified only by its fingerprint (hash). The admin decides which universities are on the first list. Only a trusted university can add a stamp, and only the university that added a stamp (or the admin) can change it to Revoked.

- Solidity `^0.8.28`, compiled with solc 0.8.28 (optimizer on, 200 runs).
- Access control: OpenZeppelin Contracts 5.6.1 `Ownable`. The owner is passed to the constructor; `scripts/deploy.ts` uses local account #0.

## Functions

| Function | Who may call | What it does | What is stored |
| --- | --- | --- | --- |
| `constructor(address initialOwner)` | Deployer | Sets the admin (owner). | Owner address |
| `registerIssuer(address issuer, string name)` | Owner only | Adds an organisation to the trusted list. Rejects zero address (`ZeroAddress`), empty name (`EmptyName`), names over 64 bytes (`NameTooLong`) and addresses registered before (`IssuerAlreadyRegistered`). Emits `IssuerRegistered(issuer, name)`. | `registered = true`, `active = true`, `registeredAt`. The **name is only in the event**, not stored. |
| `deactivateIssuer(address issuer)` | Owner only | Removes trust from an issuer, e.g. after a key leak. Rejects unknown or already inactive issuers (`IssuerNotActive`). Emits `IssuerDeactivated(issuer)`. | `active = false` |
| `isTrustedIssuer(address)` | Anyone (read-only) | Answers "is this address trusted right now?". | — |
| `getIssuer(address)` | Anyone (read-only) | Returns `(registered, active, registeredAt)`. | — |
| `issueCredential(bytes32 credentialHash)` | A currently trusted issuer | Anchors a credential hash as Active. Rejects untrusted callers (`NotTrustedIssuer`), the zero hash (`ZeroHash`) and hashes seen before (`CredentialAlreadyExists`). Emits `CredentialIssued(hash, issuer)`. | `status = Active`, `issuer`, `issuedAt` |
| `revokeCredential(bytes32 credentialHash)` | The issuer that anchored it, or the owner | Marks an Active credential as Revoked, permanently. Rejects unknown/already revoked hashes (`CredentialNotActive`) and anyone else (`NotCredentialIssuer`). A deactivated issuer may still revoke its own. Emits `CredentialRevoked(hash, issuer, revokedBy)`. | `status = Revoked`, `revokedAt` |
| `getCredentialStatus(bytes32)` | Anyone (read-only) | Returns `(status, issuer, issuedAt, revokedAt)`; status 0 = None, 1 = Active, 2 = Revoked. | — |

Non-owner calls to `registerIssuer` / `deactivateIssuer` revert with OpenZeppelin's `OwnableUnauthorizedAccount(caller)`.

## Storage review (privacy)

| Stored or emitted item | Type | Personal data? | Why it is safe |
| --- | --- | --- | --- |
| Owner address | `address` | No | A pseudonymous test account controlled by the admin role. |
| Issuer address, registered/active flags, registration time | `address`, `bool`, `uint64` | No | Identifies an organisation's key, not a person. |
| Issuer organisation name (event only) | `string` | No | An organisation name ("Demo University"), never a person's name. It is the only string in the ABI, enforced by a test. |
| Credential hash | `bytes32` | No | A keccak-256 fingerprint of a credential that includes a random UUID, so it cannot be reversed or guessed from a student ID. |
| Credential status, anchoring issuer, issue/revoke times | `uint8`, `address`, `uint64` | No | Status only. |
| `revokedBy` (event) | `address` | No | The issuer's or owner's address. |

**Not stored anywhere on-chain:** student names, student IDs, programmes, enrolment status, national ID numbers, holder DIDs, full credentials, claim codes, nonces.

**Residual privacy risk:** hashes, addresses and transaction times are public. Someone who sees a credential hash elsewhere could link it to its on-chain issue and revoke times. This is listed in `docs/security-and-limitations.md`.

## Tests

`test/IdentityRegistry.test.ts`: 25 tests covering success paths, unauthorized paths (with exact custom errors and arguments), input checks, the status life-cycle, event arguments, and two ABI privacy tests. Output: `docs/evidence/contract-tests.txt`.

A mutation check was run once by hand: removing `onlyOwner` from `registerIssuer` made exactly the "non-owner cannot register an issuer (T6)" test fail. This shows the unauthorized tests really check the revert.
