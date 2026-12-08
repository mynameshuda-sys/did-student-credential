// Deploys IdentityRegistry (owner = local account #0), registers "Demo University" (account #1),
// writes the address + ABI for the backend, and creates backend/.env on the first run.
// Run: npx hardhat run scripts/deploy.ts --network localhost
import hre, { network } from "hardhat";
import { HDNodeWallet, Mnemonic } from "ethers";
import { randomBytes } from "node:crypto";
import { existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";

const { ethers } = await network.create({ network: "localhost" });
const [owner, issuer] = await ethers.getSigners();
const registry = await ethers.deployContract("IdentityRegistry", [owner.address]);
const receipt = await registry.deploymentTransaction()!.wait();
await (await registry.registerIssuer(issuer.address, "Demo University")).wait();
const address = await registry.getAddress();

mkdirSync("deployments", { recursive: true });
writeFileSync("deployments/localhost.json", JSON.stringify({ address, owner: owner.address, blockNumber: receipt!.blockNumber }, null, 2));
writeFileSync("backend/contract_abi.json", JSON.stringify((await hre.artifacts.readArtifact("IdentityRegistry")).abi));
rmSync("backend/app.db", { force: true }); // old app data belongs to the previous chain

if (!existsSync("backend/.env")) {
  // Hardhat's PUBLICLY KNOWN local test accounts #0 and #1, derived at runtime (no key is stored in the code).
  // Local chain only: never use these keys on a real network.
  const acc = (hre.config.networks as any).default.accounts;
  const mnemonic = Mnemonic.fromPhrase(await acc.mnemonic.get(), acc.passphrase?.get ? await acc.passphrase.get() : "");
  const key = (i: number) => HDNodeWallet.fromMnemonic(mnemonic, `${acc.path}/${i}`).privateKey;
  const token = () => randomBytes(24).toString("hex");
  writeFileSync("backend/.env", [
    "RPC_URL=http://127.0.0.1:8545",
    `ADMIN_PRIVATE_KEY=${key(0)}`,
    `ISSUER_PRIVATE_KEY=${key(1)}`,
    `ADMIN_API_TOKEN=${token()}`,
    `ISSUER_API_TOKEN=${token()}`,
  ].join("\n") + "\n");
  console.log("Created backend/.env with local test values. Open it to copy the two API tokens.");
}
console.log(`IdentityRegistry deployed at ${address}; Demo University (${issuer.address}) registered.`);
