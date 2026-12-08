import { expect } from "chai";
import hre, { network } from "hardhat";

const { ethers } = await network.create();
const hash = (s: string) => ethers.keccak256(ethers.toUtf8Bytes(s));

async function setup() {
  const [owner, issuer, other, stranger] = await ethers.getSigners();
  const r = await ethers.deployContract("IdentityRegistry", [owner.address]);
  await r.registerIssuer(issuer.address, "Demo University");
  return { r, owner, issuer, other, stranger };
}

describe("IdentityRegistry", function () {
  it("owner registers an issuer; duplicates, zero address and bad names are rejected", async function () {
    const { r, issuer, other } = await setup();
    expect(await r.isTrustedIssuer(issuer.address)).to.equal(true);
    await expect(r.registerIssuer(issuer.address, "X")).to.be.revertedWithCustomError(r, "IssuerAlreadyRegistered");
    await expect(r.registerIssuer(ethers.ZeroAddress, "X")).to.be.revertedWithCustomError(r, "ZeroAddress");
    await expect(r.registerIssuer(other.address, "")).to.be.revertedWithCustomError(r, "EmptyName");
    await expect(r.registerIssuer(other.address, "x".repeat(65))).to.be.revertedWithCustomError(r, "NameTooLong");
    await expect(r.registerIssuer(other.address, "Other University")).to.emit(r, "IssuerRegistered").withArgs(other.address, "Other University");
  });

  it("non-owner cannot register or deactivate issuers (T6)", async function () {
    const { r, issuer, stranger } = await setup();
    await expect(r.connect(stranger).registerIssuer(stranger.address, "Fake"))
      .to.be.revertedWithCustomError(r, "OwnableUnauthorizedAccount").withArgs(stranger.address);
    await expect(r.connect(stranger).deactivateIssuer(issuer.address))
      .to.be.revertedWithCustomError(r, "OwnableUnauthorizedAccount").withArgs(stranger.address);
  });

  it("trusted issuer anchors a hash; untrusted, zero and duplicate hashes are rejected", async function () {
    const { r, issuer, stranger } = await setup();
    await expect(r.connect(issuer).issueCredential(hash("c1"))).to.emit(r, "CredentialIssued").withArgs(hash("c1"), issuer.address);
    expect((await r.getCredentialStatus(hash("c1")))[0]).to.equal(1n); // Active
    await expect(r.connect(stranger).issueCredential(hash("c2"))).to.be.revertedWithCustomError(r, "NotTrustedIssuer");
    await expect(r.connect(issuer).issueCredential(ethers.ZeroHash)).to.be.revertedWithCustomError(r, "ZeroHash");
    await expect(r.connect(issuer).issueCredential(hash("c1"))).to.be.revertedWithCustomError(r, "CredentialAlreadyExists");
  });

  it("only the anchoring issuer or the owner can revoke (T5)", async function () {
    const { r, owner, issuer, other, stranger } = await setup();
    await r.registerIssuer(other.address, "Other University");
    await r.connect(issuer).issueCredential(hash("c1"));
    await r.connect(issuer).issueCredential(hash("c2"));
    await expect(r.connect(other).revokeCredential(hash("c1"))).to.be.revertedWithCustomError(r, "NotCredentialIssuer");
    await expect(r.connect(stranger).revokeCredential(hash("c1"))).to.be.revertedWithCustomError(r, "NotCredentialIssuer");
    await expect(r.connect(issuer).revokeCredential(hash("c1")))
      .to.emit(r, "CredentialRevoked").withArgs(hash("c1"), issuer.address, issuer.address);
    await expect(r.connect(owner).revokeCredential(hash("c2"))).to.emit(r, "CredentialRevoked");
    expect((await r.getCredentialStatus(hash("c1")))[0]).to.equal(2n); // Revoked
    await expect(r.connect(issuer).revokeCredential(hash("c1"))).to.be.revertedWithCustomError(r, "CredentialNotActive");
    await expect(r.connect(issuer).revokeCredential(hash("unknown"))).to.be.revertedWithCustomError(r, "CredentialNotActive");
  });

  it("deactivated issuer cannot issue but can still revoke its own credentials", async function () {
    const { r, issuer } = await setup();
    await r.connect(issuer).issueCredential(hash("c1"));
    await expect(r.deactivateIssuer(issuer.address)).to.emit(r, "IssuerDeactivated").withArgs(issuer.address);
    expect(await r.isTrustedIssuer(issuer.address)).to.equal(false);
    await expect(r.connect(issuer).issueCredential(hash("c2"))).to.be.revertedWithCustomError(r, "NotTrustedIssuer");
    await expect(r.connect(issuer).revokeCredential(hash("c1"))).to.emit(r, "CredentialRevoked");
    await expect(r.deactivateIssuer(issuer.address)).to.be.revertedWithCustomError(r, "IssuerNotActive");
  });

  it("privacy: the only string in the ABI is the issuer name", async function () {
    const abi = (await hre.artifacts.readArtifact("IdentityRegistry")).abi as any[];
    const strings = abi.flatMap((item) => [...(item.inputs ?? []), ...(item.outputs ?? [])]
      .filter((p: any) => p.type === "string").map((p: any) => `${item.type}:${item.name}`));
    expect(strings.sort()).to.deep.equal(["event:IssuerRegistered", "function:registerIssuer"]);
  });
});
