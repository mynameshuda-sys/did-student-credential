// Phase 3 smoke test: send 1 ETH between two local test accounts on the running
// `npx hardhat node`, then print the transaction hash and block number.
// Run: npx hardhat run scripts/smoke-tx.ts --network localhost
import { network } from "hardhat";

const { ethers } = await network.create({ network: "localhost" });

const [from, to] = await ethers.getSigners();
const chainId = (await ethers.provider.getNetwork()).chainId;
const tx = await from.sendTransaction({ to: to.address, value: ethers.parseEther("1") });
const receipt = await tx.wait();

console.log(`chainId:     ${chainId}`);
console.log(`from:        ${from.address}`);
console.log(`to:          ${to.address}`);
console.log(`txHash:      ${tx.hash}`);
console.log(`blockNumber: ${receipt?.blockNumber}`);
