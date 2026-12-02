# Centralized vs decentralized identity

**In one line:** a centralized system keeps identity records with one organisation. A decentralized system lets the person hold their own credentials, and verifiers check them against public trust records.

Citations [S#] refer to the Sources list in `docs/research-notes.md`. Rows marked *(our inference)* are reasoning by the project team, not quotes from a source.

| Aspect | Centralized identity (one provider's database) | Decentralized identity (DIDs + verifiable credentials) |
| --- | --- | --- |
| **Control** | The provider decides what is stored, who sees it, and whether the account exists. *(our inference)* | The holder keeps the credential and chooses when to present it [S15, §2]. A DID can be controlled "without requiring permission from any other party" [S5]. |
| **Trust** | Services trust the provider's database and its login system. | Verifiers check the issuer's signature and decide for themselves which issuers to trust [S15, §5.1]. A valid signature does **not** prove the claims are true [S15, §1.1]. |
| **Privacy** | Large central stores of personal data can be breached at scale, e.g. Equifax: 147 million people [S4]. | Personal data stays with the holder; only minimal status data needs to be public. Reused identifiers still allow correlation [S15, §4.4], [S5, §10.2]. Without selective disclosure the verifier still sees the whole credential. |
| **Availability** | If the provider is down or shuts the account, the identity cannot be used. *(our inference)* | Verification needs the issuer's public key and a status record, not the issuer being online at that moment. *(our inference)* It still depends on the chain (or other registry) being reachable. |
| **Recovery** | Usually easy: reset the password, call support, prove identity again. *(our inference)* | **Weak.** Losing the key or seed phrase can mean losing access; ethereum.org says a seed phrase is "the only way you'll be able to recover your wallet" [S16]. |
| **Usability** | Familiar (username + password, "log in with…"). *(our inference)* | **Harder.** Users must manage keys and wallets and understand consent screens; mistakes "can't be reversed" [S16]. |
| **Theft resistance** | Stealing a password or database copy lets an attacker act as many people. *(our inference)* | Stealing a credential *file* is not enough if presentations need the holder's key (our holder-binding design). Stealing the holder's **key** is still enough. Phishing and malware are **not** prevented [S3]. |

## Trade-off discussion

Decentralized identity moves control and data storage from one organisation to the individual. This shrinks the "honeypot" a central database creates and lets people decide when to share. The price is responsibility: the person must protect their own keys, and if a key is lost there may be no help desk to restore it, so recovery and everyday usability are clearly worse than in centralized systems. Trust does not disappear either. It moves to the issuer and to whoever decides which issuers count as trusted, and a signature proves who issued a credential, not that its claims are true. For a university, a sensible reading is that decentralized credentials are attractive for *verification by third parties*, while issuance and recovery still need an institution standing behind them. *(our inference)*

## Our prototype vs a conventional student-ID database

*Based on what the prototype was tested to do (see `docs/test-report.md`). Statements about a conventional system describe a typical design and are our inference.*

| Aspect | Conventional student-ID database | This prototype | Better or worse? |
| --- | --- | --- | --- |
| Where student data lives | In the university's database, queried by every service | In the student's wallet; the server deletes its copy on claim | **Better** for breach exposure |
| What a library learns | Whatever the database API returns | Only the claims it requested are shown and logged (T1); but it *receives* the whole credential | **Better**, with a caveat |
| Checking a credential | Library must call the university each time | Library checks the signature itself and reads status from the chain | **Better** for independence |
| Revocation | Update a database row | On-chain status, checked on every verification (T4) | **Similar**; on-chain is public and tamper-evident |
| Tampering / forgery | Prevented by database access control | Detected by signature + trusted-issuer registry (T2, T3) | **Similar** |
| Stolen data file | A stolen password or database dump can be reused | A copied credential file fails without the holder key (T12) | **Better** |
| Stolen key / phishing | Password reset, account lock | Not prevented; no recovery | **Worse** |
| Lost device | Log in again elsewhere | Identity lost; must be re-issued | **Worse** |
| Usability | Familiar log-in | Keys, DIDs, claim codes, consent screens | **Worse** |
| Privacy of activity | The provider sees every check | Verification is between student and library; hashes and timing on-chain are public and linkable | **Mixed** |
| Who is trusted | The university's IT | Issuer signatures + whoever controls the registry owner key | **Moved, not removed** |
