> Only change: the numbering of the final-report structure (section 9 of the guide) was 9-19 in the .docx because the list numbering continued from an earlier list; it is shown here as 1-11.

BLOCKCHAIN TECHNOLOGY PROJECT  |  DEVELOPMENT GUIDE

**COMPLETE PROJECT**
**BUILDING GUIDE**

**Decentralized Digital Identity Management and Theft Prevention**

*A practical, phase-by-phase guide from research to final demonstration*

# 1. Project overview

This project explores how blockchain-supported decentralized identity can give users more control over digital credentials and help services verify identities. The prototype will use a university student identity scenario: a university issues a digital credential, a student holds it in a wallet, and a service verifies it before granting access.

The proposal's intended outcome is a conceptual framework with architecture, workflow and security features. A small working prototype is recommended to demonstrate the design; a production-ready identity platform is not required.

# 2. What the system will do

- University / issuer: registers as a trusted issuer and issues signed student credentials.

- Student / holder: receives and stores a credential in a simple digital wallet and chooses when to present it.

- Service / verifier: checks the credential's signature, issuer trust and status before allowing access.

- Blockchain: stores verification-related records such as trusted issuer information and credential status—not personal identity data.

# 3. Suggested technology stack

| **Technology** | **Use** | **Notes** |
| --- | --- | --- |
| Python + Flask | Backend APIs and verification logic | Simple and suitable for a student prototype. |
| Solidity | Smart contract | Controls issuer registration and credential status. |
| Ganache or another local EVM chain | Local blockchain testing | Avoids real transaction costs during development. |
| Remix IDE or Hardhat | Compile, deploy and test contracts | Choose one workflow and use it consistently. |
| HTML, CSS, JavaScript | Frontend screens | Build issuer, wallet and verifier pages. |
| SQLite | Application-side non-sensitive data | Do not use it as a place to expose secrets or private keys. |
| Cryptography library | Digital signatures and verification | Use established libraries and standard formats. |

# 4. Development phases

## Phase 1 — Research and understand the concepts

- Study digital identity, identity theft, centralized identity systems and their risks.

- Learn blockchain basics, decentralized identifiers (DIDs), verifiable credentials, digital signatures and wallets.

- Compare centralized and decentralized identity: control, trust, privacy, availability and recovery.

- Agree on the university student credential scenario and define what the prototype will demonstrate.

**Deliverables: short research notes, comparison table, glossary and agreed project scope.**

## Phase 2 — Requirements and system design

- Define the three roles: issuer (university), holder (student) and verifier (service provider).

- Write functional requirements: issuer registration, credential issuance, wallet display, credential presentation, verification and revocation.

- Write non-functional requirements: privacy, security, usability, reliability and understandable error messages.

- Draw a system architecture diagram, use-case diagram and activity/workflow diagram.

- Decide what data is stored off-chain and what minimal verification data is recorded on-chain.

**Deliverables: requirements list, architecture, use-case diagram, workflow and data-flow design.**

## Phase 3 — Development environment setup

- Install Python, VS Code and the chosen Solidity development tools.

- Set up a local Ethereum-compatible blockchain and create test accounts.

- Connect a development wallet such as MetaMask to the local chain if needed.

- Create the project folders and a Python virtual environment; install Flask and required libraries.

- Run a basic contract deployment or test transaction to confirm the environment works.

**Deliverables: working development environment, project repository/folder and successful test transaction.**

## Phase 4 — Smart contract development

- Create an issuer registry so authorized issuers can be added and checked.

- Create a credential-status registry using a credential identifier or hash; do not put names, CNICs, student numbers or full credentials on-chain.

- Add a revocation function restricted to an authorized issuer or administrator.

- Add access control, input checks and clear events for important contract actions.

- Test successful and unauthorized calls, then deploy the contract to the local blockchain.

**Deliverables: Solidity contract, deployment details and contract test results.**

## Phase 5 — Credential issuance and student wallet

- Design a simple credential structure containing only the required claims, such as student identifier, institution and programme.

- Have the university/issuer create the credential and digitally sign it with an issuer-controlled key.

- Build a basic student wallet page to receive, store and display the credential.

- Protect signing keys; never place issuer private keys in frontend code or in the student's wallet.

- For a prototype, use test identities and synthetic data rather than real personal information.

**Deliverables: credential format, issuance flow and working wallet screen.**

## Phase 6 — Credential presentation and verification

- Build a verifier page where a service requests the information needed for a particular access decision.

- Allow the holder to present the credential or a suitable proof.

- Verify the digital signature and confirm that it was issued by a trusted issuer.

- Query the blockchain contract for the credential's current status.

- Grant access only if the credential is authentic, the issuer is trusted and the credential is active; otherwise show a clear rejection reason.

- Avoid collecting or revealing more personal information than the service needs.

**Deliverables: verifier interface, backend verification endpoint and successful/failed verification demonstrations.**

## Phase 7 — Integration and security testing

- Connect the frontend, Flask backend, signature verification and smart contract.

- Test a valid credential, fake credential, modified credential, untrusted issuer, revoked credential and missing credential.

- Test that an unauthorized account cannot register issuers or revoke credentials.

- Check that personal information is not written to blockchain transactions, logs or public screens unnecessarily.

- Document key-loss and recovery limitations; do not claim the system prevents phishing or stolen-key attacks.

- Compare the prototype with a conventional centralized approach and discuss trade-offs.

**Deliverables: integrated prototype, test-case table, screenshots, results and security/limitations analysis.**

## Phase 8 — Final report and presentation

- Prepare the report using the structure below and include diagrams and implementation screenshots.

- Prepare a short live demonstration using test accounts and sample credentials.

- Explain what blockchain contributes, what remains off-chain and why.

- Present test results honestly, including failures, limitations and possible future improvements.

- Make sure every group member can explain the end-to-end workflow.

**Deliverables: final report, slides, source code, setup instructions and demonstration.**

# 5. End-to-end system workflow

1. The university is approved and registered as a trusted issuer.

2. The student receives a digitally signed credential from the university.

3. The student stores the credential in their digital wallet.

4. A service asks the student to prove a required identity or student attribute.

5. The student presents the credential or proof.

6. The verifier checks the signature and trusted issuer information.

7. The verifier checks the credential's status on the blockchain.

8. If all checks pass, the service grants access; if any check fails or the credential is revoked, access is denied.

# 6. Minimum prototype screens

- Issuer / Admin: register or view trusted issuers; issue and revoke credentials.

- Student Wallet: view received credential and present it to a verifier.

- Verifier: submit a credential/proof and display valid or invalid status with the reason.

- Blockchain / Activity view (optional): show issuer and status transactions using non-sensitive identifiers.

# 7. Testing checklist

| **Test case** | **Expected result** | **Evidence to capture** |
| --- | --- | --- |
| Valid credential from trusted issuer | Accept / access granted | Verification result screenshot |
| Credential content changed after signing | Reject | Error/result screenshot |
| Credential from unknown issuer | Reject | Issuer check result |
| Credential revoked by issuer | Reject | Revocation transaction and verifier result |
| Unauthorized account tries to revoke | Reject transaction | Contract test output |
| No credential or incomplete proof | Reject or request required proof | Verifier result |
| Sensitive data check | No personal data stored on-chain | Contract/storage review |

# 8. Suggested group task division

| **Workstream** | **Main responsibilities** |
| --- | --- |
| Member 1 — Research and documentation | Research, literature review, requirements, report editing and references. |
| Member 2 — Blockchain and smart contract | Local chain setup, Solidity contract, issuer registry, status and revocation tests. |
| Member 3 — Backend and credentials | Flask APIs, credential structure, signing/verification logic and wallet data flow. |
| Member 4 — Frontend and evaluation | User interfaces, integration support, test execution, screenshots and presentation. |

All members should review the architecture and test the complete system together. The workstreams are a suggested split; adjust them to each member's skills and workload.

# 9. Final report structure

1. Introduction and problem statement

2. Objectives and scope

3. Background / literature review

4. Existing centralized approach and its limitations

5. Proposed decentralized identity solution

6. Requirements and system architecture

7. Tools and technologies

8. Implementation and workflow

9. Testing, results and evaluation

10. Security, privacy, limitations and future work

11. Conclusion and references

# 10. Important design and security rules

- Do not store sensitive personal information or full credentials on a public blockchain. Store only the minimum verification records needed.

- A blockchain record does not prove that every claim in a credential is true; trust depends on the issuer and the issuance process.

- Use established cryptographic libraries and standard credential/signature approaches rather than inventing your own cryptography.

- Protect issuer private keys. Use test keys during development and never commit secrets to source control.

- A decentralized identity system does not automatically stop phishing, malware, social engineering or stolen private keys.

- Plan for key loss, recovery, revocation, privacy, usability, governance and scalability; discuss these as limitations and design considerations.

# 11. Definition of project completion

The project is ready for submission when you can demonstrate all of the following:

- A trusted issuer can be registered.

- The issuer can issue a digitally signed test credential.

- A student can view and present the credential from the wallet.

- A verifier can validate the signature, issuer and blockchain status.

- A valid credential is accepted and an invalid or revoked credential is rejected.

- Unauthorized contract actions are blocked.

- The report explains the architecture, workflow, tests, privacy choices and limitations.

# 12. Recommended order of work

Do not start by building every screen. Complete Phase 1 and Phase 2 first, approve the workflow, then build and test the blockchain contract independently. After that, implement credential issuance and verification, connect the interfaces, and finish with security testing and documentation. Keep the prototype small and demonstrable.

Decentralized Digital Identity Management and Theft Prevention
