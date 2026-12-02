// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import {Ownable} from "@openzeppelin/contracts/access/Ownable.sol";

/// @title IdentityRegistry
/// @notice An on-chain "notice board" for a student-credential prototype.
///         It keeps (1) the list of trusted credential issuers and
///         (2) the status of each credential, identified only by its hash.
/// @dev PRIVACY: this contract never stores personal data. The only string
///      anywhere in it is an issuer's organisation name, which is emitted in
///      an event and not stored or returned by any function.
contract IdentityRegistry is Ownable {
    /// @notice The life-cycle of a credential hash: never seen, active, or revoked.
    enum Status {
        None,
        Active,
        Revoked
    }

    struct IssuerRecord {
        bool registered;
        bool active;
        uint64 registeredAt;
    }

    struct CredentialRecord {
        Status status;
        address issuer;
        uint64 issuedAt;
        uint64 revokedAt;
    }

    /// @notice Maximum length of an issuer organisation name, in bytes.
    uint256 public constant MAX_NAME_LENGTH = 64;

    mapping(address => IssuerRecord) private _issuers;
    mapping(bytes32 => CredentialRecord) private _credentials;

    // ----- Events -----
    event IssuerRegistered(address indexed issuer, string name);
    event IssuerDeactivated(address indexed issuer);
    event CredentialIssued(bytes32 indexed credentialHash, address indexed issuer);
    event CredentialRevoked(bytes32 indexed credentialHash, address indexed issuer, address indexed revokedBy);

    // ----- Errors -----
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

    /// Sets who owns the registry (the admin). Only the owner can add or remove trusted issuers.
    constructor(address initialOwner) Ownable(initialOwner) {}

    // =========================================================================
    // Issuers
    // =========================================================================

    /// Adds an organisation (for example "Demo University") to the trusted issuer list.
    /// Only the owner may call it. The address must not be zero or already registered,
    /// and the name must be 1-64 bytes. The name is announced in an event, not stored.
    function registerIssuer(address issuer, string calldata name) external onlyOwner {
        if (issuer == address(0)) revert ZeroAddress();
        uint256 nameLength = bytes(name).length;
        if (nameLength == 0) revert EmptyName();
        if (nameLength > MAX_NAME_LENGTH) revert NameTooLong();
        if (_issuers[issuer].registered) revert IssuerAlreadyRegistered(issuer);

        _issuers[issuer] = IssuerRecord({registered: true, active: true, registeredAt: uint64(block.timestamp)});
        emit IssuerRegistered(issuer, name);
    }

    /// Removes an issuer's trusted status, for example if its key is leaked.
    /// Only the owner may call it. Credentials it signed will then fail verification
    /// as "untrusted issuer". The issuer can still revoke its own credentials.
    function deactivateIssuer(address issuer) external onlyOwner {
        if (!_issuers[issuer].active) revert IssuerNotActive(issuer);
        _issuers[issuer].active = false;
        emit IssuerDeactivated(issuer);
    }

    /// Answers "is this address currently a trusted issuer?". Anyone may call it, free of charge.
    function isTrustedIssuer(address issuer) external view returns (bool) {
        return _issuers[issuer].active;
    }

    /// Returns whether an address was ever registered, whether it is active now,
    /// and when it was registered. Anyone may call it.
    function getIssuer(address issuer) external view returns (bool registered, bool active, uint64 registeredAt) {
        IssuerRecord storage r = _issuers[issuer];
        return (r.registered, r.active, r.registeredAt);
    }

    // =========================================================================
    // Credentials
    // =========================================================================

    /// Records ("anchors") a credential's hash as Active. Only a currently trusted
    /// issuer may call it. The hash must not be zero and must not already exist.
    /// Only the fingerprint is stored; the credential itself stays off-chain.
    function issueCredential(bytes32 credentialHash) external {
        if (!_issuers[msg.sender].active) revert NotTrustedIssuer(msg.sender);
        if (credentialHash == bytes32(0)) revert ZeroHash();
        if (_credentials[credentialHash].status != Status.None) revert CredentialAlreadyExists(credentialHash);

        _credentials[credentialHash] = CredentialRecord({
            status: Status.Active,
            issuer: msg.sender,
            issuedAt: uint64(block.timestamp),
            revokedAt: 0
        });
        emit CredentialIssued(credentialHash, msg.sender);
    }

    /// Marks an Active credential as Revoked. Only the issuer that anchored it, or the
    /// owner, may call it. A deactivated issuer may still revoke its own credentials.
    /// Revoking is permanent.
    function revokeCredential(bytes32 credentialHash) external {
        CredentialRecord storage c = _credentials[credentialHash];
        if (c.status != Status.Active) revert CredentialNotActive(credentialHash);
        if (msg.sender != c.issuer && msg.sender != owner()) {
            revert NotCredentialIssuer(msg.sender, credentialHash);
        }
        c.status = Status.Revoked;
        c.revokedAt = uint64(block.timestamp);
        emit CredentialRevoked(credentialHash, c.issuer, msg.sender);
    }

    /// Returns a credential hash's status (None, Active or Revoked), the issuer that
    /// anchored it, and when it was issued and revoked (0 if not). Anyone may call it.
    function getCredentialStatus(bytes32 credentialHash)
        external
        view
        returns (Status status, address issuer, uint64 issuedAt, uint64 revokedAt)
    {
        CredentialRecord storage c = _credentials[credentialHash];
        return (c.status, c.issuer, c.issuedAt, c.revokedAt);
    }
}
