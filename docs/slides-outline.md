# Slides outline (11 slides, ~10 minutes with the demo)

| # | Title | Message in one sentence | Visual |
| --- | --- | --- | --- |
| 1 | Decentralized Digital Identity: a student credential prototype | We built a working demo of a student ID the student controls, verified with a blockchain that holds no personal data. | Title + team names |
| 2 | The problem | Centralized identity databases are single points of failure and attractive breach targets (e.g. Equifax: 147 million people). | Research notes §3, source S4 |
| 3 | The idea: issuer, holder, verifier | The university signs, the student holds and chooses when to share, and the library checks. | Use-case diagram (`docs/architecture.md` b) |
| 4 | What goes on-chain, and what does not | Only trusted issuers and a hash + status per credential go on-chain; the credential and all keys stay off-chain. | Data-flow diagram (`docs/architecture.md` d) |
| 5 | Architecture | Four browser pages, one Flask backend, SQLite for short-lived data, and one smart contract on a local Hardhat chain. | System diagram (`docs/architecture.md` a) |
| 6 | How a check works | The verifier runs seven checks in a fixed order and grants access only if all pass; any error denies. | Sequence diagram (`docs/architecture.md` c) |
| 7 | Live demo | Issue → claim → present (granted) → revoke → present (denied) → tamper (bad signature). | Live, or backup screenshots in `docs/evidence/ui/` |
| 8 | Testing | Every test case in the guide plus extras passes, including unauthorized contract calls and a PII scan of the whole chain. | Summary table from `docs/test-report.md` |
| 9 | Security and privacy choices | Fail closed, holder binding with one-time nonces, strict CSP, textContent only, no secrets in git (secret scan). | Checklist from `docs/security-and-limitations.md` |
| 10 | Limitations, honestly | No key recovery, a stolen key or phishing still works, no selective disclosure, and the chain does not prove the claims are true. | Limitations list |
| 11 | Conclusion and future work | Decentralized credentials move control to the student and make verification independent, but recovery, usability and governance need real solutions. | Future work: selective disclosure, standard proof formats, key recovery, multi-party governance |
