import os, json, web3
from web3 import Web3
from solcx import compile_source, install_solc

install_solc("0.8.28")

SOL_SOURCE = '''
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract ProductHashStore {
    mapping(string => string) private hashes;
    event HashStored(string productCode, string hash, uint256 timestamp);

    function store(string memory productCode, string memory hashValue) public {
        hashes[productCode] = hashValue;
        emit HashStored(productCode, hashValue, block.timestamp);
    }

    function get(string memory productCode) public view returns (string memory) {
        return hashes[productCode];
    }
}
'''

w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:7545"))
assert w3.is_connected(), "Cannot connect to Ganache"
print(f"Connected. Chain ID: {w3.eth.chain_id}")
print(f"Block number: {w3.eth.block_number}")

compiled = compile_source(SOL_SOURCE, output_values=["abi", "bin"])
contract_id, contract_data = list(compiled.items())[0]
abi = contract_data["abi"]
bytecode = contract_data["bin"]
print(f"Compiled {contract_id}")

acct = w3.eth.accounts[0]
print(f"Deployer: {acct} (balance: {w3.eth.get_balance(acct) / 1e18} ETH)")

Contract = w3.eth.contract(abi=abi, bytecode=bytecode)
tx_hash = Contract.constructor().transact({"from": acct})
receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
contract_address = receipt["contractAddress"]
print(f"Deployed contract at: {contract_address}")

contract = w3.eth.contract(address=contract_address, abi=abi)
tx_hash = contract.functions.store("TEST", "0xabc123").transact({"from": acct})
w3.eth.wait_for_transaction_receipt(tx_hash)
result = contract.functions.get("TEST").call()
assert result == "0xabc123", f"Store/get failed: {result}"
print("Store/Get test passed!")

info = {"address": contract_address, "abi": abi}
with open("blockchain.json", "w") as f:
    json.dump(info, f, indent=2)
print("Saved blockchain.json")
