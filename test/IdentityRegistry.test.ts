import { expect } from "chai";
import hre, { network } from "hardhat";
import { anyValue } from "@nomicfoundation/hardhat-ethers-chai-matchers/withArgs";

const { ethers } = await network.create();

const Status = { None: 0n, Active: 1n, Revoked: 2n } as const;
const ZERO_HASH = ethers.ZeroHash;
// A credential hash is keccak256 of a canonical credential containing a random id.
// Tests only need distinct, non-zero bytes32 values.
const hashOf = (label: string) => ethers.keccak256(ethers.toUtf8Bytes(label));

async function deploy() {
  const [owner, issuer, otherIssuer, stranger] = await ethers.getSigners();
  const registry = await ethers.deployContract("IdentityRegistry", [owner.address]);
  return { registry, owner, issuer, otherIssuer, stranger };
}

async function deployWithIssuer() {
  const ctx = await deploy();
  await ctx.registry.registerIssuer(ctx.issuer.address, "Demo University");
  return ctx;
}

async function blockTime(tx: { wait: () => Promise<any> }): Promise<bigint> {
  const receipt = await tx.wait();
  const block = await ethers.provider.getBlock(receipt.blockNumber);
  return BigInt(block!.timestamp);
}

describe("IdentityRegistry", function () {
  describe("deployment", function () {
    it("sets the owner passed to the constructor", async function () {
      const { registry, owner } = await deploy();
      expect(await registry.owner()).to.equal(owner.address);
    });
  });

  describe("issuer registry", function () {
    it("owner registers an issuer (event + state)", async function () {
      const { registry, issuer } = await deploy();
      const tx = registry.registerIssuer(issuer.address, "Demo University");
      await expect(tx).to.emit(registry, "IssuerRegistered").withArgs(issuer.address, "Demo University");
      const at = await blockTime(await tx);
      expect(await registry.isTrustedIssuer(issuer.address)).to.equal(true);
      const [registered, active, registeredAt] = await registry.getIssuer(issuer.address);
      expect(registered).to.equal(true);
      expect(active).to.equal(true);
      expect(registeredAt).to.equal(at);
    });

    it("non-owner cannot register an issuer (T6)", async function () {
      const { registry, issuer, stranger } = await deploy();
      await expect(registry.connect(stranger).registerIssuer(issuer.address, "Fake University"))
        .to.be.revertedWithCustomError(registry, "OwnableUnauthorizedAccount")
        .withArgs(stranger.address);
      expect(await registry.isTrustedIssuer(issuer.address)).to.equal(false);
    });

    it("rejects duplicate registration", async function () {
      const { registry, issuer } = await deployWithIssuer();
      await expect(registry.registerIssuer(issuer.address, "Demo University"))
        .to.be.revertedWithCustomError(registry, "IssuerAlreadyRegistered")
        .withArgs(issuer.address);
    });

    it("rejects re-registration after deactivation", async function () {
      const { registry, issuer } = await deployWithIssuer();
      await registry.deactivateIssuer(issuer.address);
      await expect(registry.registerIssuer(issuer.address, "Demo University"))
        .to.be.revertedWithCustomError(registry, "IssuerAlreadyRegistered")
        .withArgs(issuer.address);
    });

    it("rejects the zero address", async function () {
      const { registry } = await deploy();
      await expect(registry.registerIssuer(ethers.ZeroAddress, "Demo University")).to.be.revertedWithCustomError(
        registry,
        "ZeroAddress",
      );
    });

    it("rejects an empty name and a name over 64 bytes", async function () {
      const { registry, issuer } = await deploy();
      await expect(registry.registerIssuer(issuer.address, "")).to.be.revertedWithCustomError(registry, "EmptyName");
      await expect(registry.registerIssuer(issuer.address, "x".repeat(65))).to.be.revertedWithCustomError(
        registry,
        "NameTooLong",
      );
      await expect(registry.registerIssuer(issuer.address, "x".repeat(64))).to.emit(registry, "IssuerRegistered");
    });

    it("owner deactivates an issuer", async function () {
      const { registry, issuer } = await deployWithIssuer();
      await expect(registry.deactivateIssuer(issuer.address))
        .to.emit(registry, "IssuerDeactivated")
        .withArgs(issuer.address);
      expect(await registry.isTrustedIssuer(issuer.address)).to.equal(false);
      const [registered, active] = await registry.getIssuer(issuer.address);
      expect(registered).to.equal(true);
      expect(active).to.equal(false);
    });

    it("non-owner cannot deactivate an issuer", async function () {
      const { registry, issuer, stranger } = await deployWithIssuer();
      await expect(registry.connect(stranger).deactivateIssuer(issuer.address))
        .to.be.revertedWithCustomError(registry, "OwnableUnauthorizedAccount")
        .withArgs(stranger.address);
      expect(await registry.isTrustedIssuer(issuer.address)).to.equal(true);
    });

    it("rejects deactivating an unknown or already inactive issuer", async function () {
      const { registry, issuer, stranger } = await deployWithIssuer();
      await expect(registry.deactivateIssuer(stranger.address))
        .to.be.revertedWithCustomError(registry, "IssuerNotActive")
        .withArgs(stranger.address);
      await registry.deactivateIssuer(issuer.address);
      await expect(registry.deactivateIssuer(issuer.address))
        .to.be.revertedWithCustomError(registry, "IssuerNotActive")
        .withArgs(issuer.address);
    });
  });

  describe("credential anchoring", function () {
    it("trusted issuer anchors a hash (event + Active status)", async function () {
      const { registry, issuer } = await deployWithIssuer();
      const h = hashOf("credential-1");
      const tx = registry.connect(issuer).issueCredential(h);
      await expect(tx).to.emit(registry, "CredentialIssued").withArgs(h, issuer.address);
      const at = await blockTime(await tx);
      const [status, who, issuedAt, revokedAt] = await registry.getCredentialStatus(h);
      expect(status).to.equal(Status.Active);
      expect(who).to.equal(issuer.address);
      expect(issuedAt).to.equal(at);
      expect(revokedAt).to.equal(0n);
    });

    it("untrusted account cannot anchor", async function () {
      const { registry, stranger } = await deployWithIssuer();
      const h = hashOf("credential-1");
      await expect(registry.connect(stranger).issueCredential(h))
        .to.be.revertedWithCustomError(registry, "NotTrustedIssuer")
        .withArgs(stranger.address);
      const [status] = await registry.getCredentialStatus(h);
      expect(status).to.equal(Status.None);
    });

    it("rejects the zero hash", async function () {
      const { registry, issuer } = await deployWithIssuer();
      await expect(registry.connect(issuer).issueCredential(ZERO_HASH)).to.be.revertedWithCustomError(
        registry,
        "ZeroHash",
      );
    });

    it("rejects a duplicate hash, even from another trusted issuer", async function () {
      const { registry, issuer, otherIssuer } = await deployWithIssuer();
      await registry.registerIssuer(otherIssuer.address, "Other University");
      const h = hashOf("credential-1");
      await registry.connect(issuer).issueCredential(h);
      await expect(registry.connect(issuer).issueCredential(h))
        .to.be.revertedWithCustomError(registry, "CredentialAlreadyExists")
        .withArgs(h);
      await expect(registry.connect(otherIssuer).issueCredential(h))
        .to.be.revertedWithCustomError(registry, "CredentialAlreadyExists")
        .withArgs(h);
    });
  });

  describe("revocation", function () {
    it("issuer revokes its own credential", async function () {
      const { registry, issuer } = await deployWithIssuer();
      const h = hashOf("credential-1");
      await registry.connect(issuer).issueCredential(h);
      const tx = registry.connect(issuer).revokeCredential(h);
      await expect(tx).to.emit(registry, "CredentialRevoked").withArgs(h, issuer.address, issuer.address);
      const at = await blockTime(await tx);
      const [status, who, , revokedAt] = await registry.getCredentialStatus(h);
      expect(status).to.equal(Status.Revoked);
      expect(who).to.equal(issuer.address);
      expect(revokedAt).to.equal(at);
    });

    it("a different trusted issuer cannot revoke it (T5)", async function () {
      const { registry, issuer, otherIssuer } = await deployWithIssuer();
      await registry.registerIssuer(otherIssuer.address, "Other University");
      const h = hashOf("credential-1");
      await registry.connect(issuer).issueCredential(h);
      await expect(registry.connect(otherIssuer).revokeCredential(h))
        .to.be.revertedWithCustomError(registry, "NotCredentialIssuer")
        .withArgs(otherIssuer.address, h);
      const [status] = await registry.getCredentialStatus(h);
      expect(status).to.equal(Status.Active);
    });

    it("an unrelated account cannot revoke it (T5)", async function () {
      const { registry, issuer, stranger } = await deployWithIssuer();
      const h = hashOf("credential-1");
      await registry.connect(issuer).issueCredential(h);
      await expect(registry.connect(stranger).revokeCredential(h))
        .to.be.revertedWithCustomError(registry, "NotCredentialIssuer")
        .withArgs(stranger.address, h);
    });

    it("the owner can revoke any credential", async function () {
      const { registry, owner, issuer } = await deployWithIssuer();
      const h = hashOf("credential-1");
      await registry.connect(issuer).issueCredential(h);
      await expect(registry.connect(owner).revokeCredential(h))
        .to.emit(registry, "CredentialRevoked")
        .withArgs(h, issuer.address, owner.address);
    });

    it("rejects revoking an unknown hash", async function () {
      const { registry, issuer } = await deployWithIssuer();
      const h = hashOf("never-issued");
      await expect(registry.connect(issuer).revokeCredential(h))
        .to.be.revertedWithCustomError(registry, "CredentialNotActive")
        .withArgs(h);
    });

    it("rejects revoking an already revoked hash", async function () {
      const { registry, issuer } = await deployWithIssuer();
      const h = hashOf("credential-1");
      await registry.connect(issuer).issueCredential(h);
      await registry.connect(issuer).revokeCredential(h);
      await expect(registry.connect(issuer).revokeCredential(h))
        .to.be.revertedWithCustomError(registry, "CredentialNotActive")
        .withArgs(h);
    });
  });

  describe("status life-cycle", function () {
    it("reads None, then Active, then Revoked", async function () {
      const { registry, issuer } = await deployWithIssuer();
      const h = hashOf("credential-1");
      let [status, who] = await registry.getCredentialStatus(h);
      expect(status).to.equal(Status.None);
      expect(who).to.equal(ethers.ZeroAddress);
      await registry.connect(issuer).issueCredential(h);
      [status] = await registry.getCredentialStatus(h);
      expect(status).to.equal(Status.Active);
      await registry.connect(issuer).revokeCredential(h);
      [status] = await registry.getCredentialStatus(h);
      expect(status).to.equal(Status.Revoked);
    });

    it("deactivated issuer cannot issue but can revoke its own credentials", async function () {
      const { registry, issuer } = await deployWithIssuer();
      const h1 = hashOf("credential-1");
      await registry.connect(issuer).issueCredential(h1);
      await registry.deactivateIssuer(issuer.address);
      await expect(registry.connect(issuer).issueCredential(hashOf("credential-2")))
        .to.be.revertedWithCustomError(registry, "NotTrustedIssuer")
        .withArgs(issuer.address);
      await expect(registry.connect(issuer).revokeCredential(h1))
        .to.emit(registry, "CredentialRevoked")
        .withArgs(h1, issuer.address, issuer.address);
    });
  });

  describe("events", function () {
    it("indexes the credential hash and issuer in CredentialIssued / CredentialRevoked", async function () {
      const { registry, issuer } = await deployWithIssuer();
      const h = hashOf("credential-1");
      await registry.connect(issuer).issueCredential(h);
      await registry.connect(issuer).revokeCredential(h);
      const issued = await registry.queryFilter(registry.filters.CredentialIssued(h, issuer.address));
      const revoked = await registry.queryFilter(registry.filters.CredentialRevoked(h, issuer.address));
      expect(issued).to.have.length(1);
      expect(revoked).to.have.length(1);
      await expect(registry.registerIssuer(ethers.Wallet.createRandom().address, "X")).to.emit(
        registry,
        "IssuerRegistered",
      ).withArgs(anyValue, "X");
    });
  });

  describe("privacy (NFR-1)", function () {
    it("no function other than registerIssuer takes or returns a string", async function () {
      const artifact = await hre.artifacts.readArtifact("IdentityRegistry");
      const offenders: string[] = [];
      const hasString = (params: any[] = []): boolean =>
        params.some((p) => String(p.type).startsWith("string") || hasString(p.components));
      for (const item of artifact.abi as any[]) {
        if (item.type !== "function") continue;
        if (hasString(item.inputs) && item.name !== "registerIssuer") offenders.push(`${item.name} (input)`);
        if (hasString(item.outputs)) offenders.push(`${item.name} (output)`);
      }
      expect(offenders, `functions exposing strings: ${offenders.join(", ")}`).to.deep.equal([]);
    });

    it("the only string anywhere in the ABI is the issuer name (registerIssuer input + IssuerRegistered event)", async function () {
      const artifact = await hre.artifacts.readArtifact("IdentityRegistry");
      const stringParams: string[] = [];
      for (const item of artifact.abi as any[]) {
        for (const p of [...(item.inputs ?? []), ...(item.outputs ?? [])]) {
          if (String(p.type).startsWith("string")) stringParams.push(`${item.type}:${item.name}.${p.name}`);
        }
      }
      expect(stringParams.sort()).to.deep.equal(["event:IssuerRegistered.name", "function:registerIssuer.name"]);
    });
  });
});
