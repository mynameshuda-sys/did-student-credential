// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import {Ownable} from "@openzeppelin/contracts/access/Ownable.sol";

/// On-chain "notice board": trusted credential issuers + the status of each credential hash.
/// Stores NO personal data. The only text is an issuer's organisation name, emitted in an event.
contract IdentityRegistry is Ownable {
    enum Status { None, Active, Revoked }
    struct Issuer { bool registered; bool active; uint64 registeredAt; }
    struct Credential { Status status; address issuer; uint64 issuedAt; uint64 revokedAt; }

    mapping(address => Issuer) private _issuers;
    mapping(bytes32 => Credential) private _credentials;

    event IssuerRegistered(address indexed issuer, string name);
    event IssuerDeactivated(address indexed issuer);
    event CredentialIssued(bytes32 indexed credentialHash, address indexed issuer);
    event CredentialRevoked(bytes32 indexed credentialHash, address indexed issuer, address indexed revokedBy);

    error ZeroAddress();
    error EmptyName();
    error NameTooLong();
    error IssuerAlreadyRegistered(address issuer);
    error IssuerNotActive(address issuer);
    error NotTrustedIssuer(address caller);
    error ZeroHash();
    error CredentialAlreadyExists(bytes32 credentialHash);
    error CredentialNotActive(bytes32 credentialHash);
    error NotCredentialIssuer(address caller, bytes32 credentialHash);

    constructor(address initialOwner) Ownable(initialOwner) {}

    /// Owner adds an organisation to the trusted issuer list (name 1-64 bytes, address new and non-zero).
    function registerIssuer(address issuer, string calldata name) external onlyOwner {
        if (issuer == address(0)) revert ZeroAddress();
        if (bytes(name).length == 0) revert EmptyName();
        if (bytes(name).length > 64) revert NameTooLong();
        if (_issuers[issuer].registered) revert IssuerAlreadyRegistered(issuer);
        _issuers[issuer] = Issuer(true, true, uint64(block.timestamp));
        emit IssuerRegistered(issuer, name);
    }

    /// Owner removes an issuer's trust (e.g. after a key leak). Its credentials then fail verification.
    function deactivateIssuer(address issuer) external onlyOwner {
        if (!_issuers[issuer].active) revert IssuerNotActive(issuer);
        _issuers[issuer].active = false;
        emit IssuerDeactivated(issuer);
    }

    function isTrustedIssuer(address issuer) external view returns (bool) {
        return _issuers[issuer].active;
    }

    function getIssuer(address issuer) external view returns (bool registered, bool active, uint64 registeredAt) {
        Issuer storage i = _issuers[issuer];
        return (i.registered, i.active, i.registeredAt);
    }

    /// A trusted issuer records a credential's hash as Active. Only the fingerprint goes on-chain.
    function issueCredential(bytes32 credentialHash) external {
        if (!_issuers[msg.sender].active) revert NotTrustedIssuer(msg.sender);
        if (credentialHash == bytes32(0)) revert ZeroHash();
        if (_credentials[credentialHash].status != Status.None) revert CredentialAlreadyExists(credentialHash);
        _credentials[credentialHash] = Credential(Status.Active, msg.sender, uint64(block.timestamp), 0);
        emit CredentialIssued(credentialHash, msg.sender);
    }

    /// The anchoring issuer (even if deactivated) or the owner permanently revokes an Active credential.
    function revokeCredential(bytes32 credentialHash) external {
        Credential storage c = _credentials[credentialHash];
        if (c.status != Status.Active) revert CredentialNotActive(credentialHash);
        if (msg.sender != c.issuer && msg.sender != owner()) revert NotCredentialIssuer(msg.sender, credentialHash);
        c.status = Status.Revoked;
        c.revokedAt = uint64(block.timestamp);
        emit CredentialRevoked(credentialHash, c.issuer, msg.sender);
    }

    function getCredentialStatus(bytes32 credentialHash)
        external view returns (Status status, address issuer, uint64 issuedAt, uint64 revokedAt)
    {
        Credential storage c = _credentials[credentialHash];
        return (c.status, c.issuer, c.issuedAt, c.revokedAt);
    }
}
