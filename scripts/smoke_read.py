"""Phase 3 smoke test, Python side: read a transaction from the local chain with web3.py.

Usage: .venv\\Scripts\\python.exe scripts\\smoke_read.py <txHash>
"""
import sys

from web3 import Web3

w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:8545", request_kwargs={"timeout": 5}))
if not w3.is_connected():
    sys.exit("FAIL: cannot reach http://127.0.0.1:8545 - is `npx hardhat node` running?")

print(f"chainId:      {w3.eth.chain_id}")
print(f"latest block: {w3.eth.block_number}")
if len(sys.argv) > 1:
    receipt = w3.eth.get_transaction_receipt(sys.argv[1])
    print(f"tx {sys.argv[1]} is in block {receipt['blockNumber']} (status {receipt['status']})")
