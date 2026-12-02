// Registers "Demo University" (local test account #1) as a trusted issuer, so the demo
// starts ready. Safe to run more than once: it skips if already registered.
// Run: npx hardhat run scripts/seed-demo.ts --network localhost
import { network } from "hardhat";
import { readFileSync } from "node:fs";

const { ethers } = await network.create({ network: "localhost" });

const deployment = JSON.parse(readFileSync("deployments/localhost.json", "utf8"));
const [owner, issuer] = await ethers.getSigners();
const registry = await ethers.getContractAt("IdentityRegistry", deployment.address, owner);

const [registered, active] = await registry.getIssuer(issuer.address);
if (registered) {
  console.log(`Demo University (${issuer.address}) already registered; active=${active}. Nothing to do.`);
} else {
  const tx = await registry.registerIssuer(issuer.address, "Demo University");
  const receipt = await tx.wait();
  console.log(`Registered Demo University (${issuer.address}) as trusted issuer. tx ${tx.hash} (block ${receipt?.blockNumber})`);
}
