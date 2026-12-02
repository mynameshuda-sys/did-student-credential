// Deploys IdentityRegistry to the running local node with account #0 as owner.
// Writes deployments/localhost.json and copies the ABI to backend/app/contract_abi.json.
// Run: npx hardhat run scripts/deploy.ts --network localhost
import hre, { network } from "hardhat";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

const { ethers } = await network.create({ network: "localhost" });

const [owner] = await ethers.getSigners();
const { chainId } = await ethers.provider.getNetwork();
if (chainId !== 31337n) {
  throw new Error(`Refusing to deploy: expected local chain 31337, got ${chainId}`);
}

const registry = await ethers.deployContract("IdentityRegistry", [owner.address]);
await registry.waitForDeployment();
const receipt = await registry.deploymentTransaction()!.wait();
const address = await registry.getAddress();

const deployment = {
  network: "localhost",
  chainId: Number(chainId),
  address,
  owner: owner.address,
  blockNumber: receipt!.blockNumber,
  txHash: receipt!.hash,
  deployedAt: new Date().toISOString(),
};

mkdirSync("deployments", { recursive: true });
writeFileSync(path.join("deployments", "localhost.json"), JSON.stringify(deployment, null, 2) + "\n");

const artifact = await hre.artifacts.readArtifact("IdentityRegistry");
writeFileSync(path.join("backend", "app", "contract_abi.json"), JSON.stringify(artifact.abi, null, 2) + "\n");

console.log(`IdentityRegistry deployed at ${address} (block ${deployment.blockNumber}, owner ${owner.address})`);
console.log("Wrote deployments/localhost.json and backend/app/contract_abi.json");
