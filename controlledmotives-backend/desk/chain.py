"""Publishing a batch root to the ProvenanceAnchor contract. web3 is imported only when you actually publish."""
import json
import os

ABI_PATH = os.path.join(os.path.dirname(__file__), 'contracts', 'ProvenanceAnchor.abi.json')


def load_abi():
    with open(ABI_PATH, encoding='utf-8') as fh:
        return json.load(fh)


def send_root(w3, contract_address, private_key, root_hex, leaf_count, wait=180):
    """Sends anchor(root, count) and waits for the receipt. Returns dict(chain_id, tx_hash, block_number, contract)."""
    from web3 import Web3
    addr = Web3.to_checksum_address(contract_address)
    contract = w3.eth.contract(address=addr, abi=load_abi())
    account = w3.eth.account.from_key(private_key)
    if contract.functions.publisher().call() != account.address:
        raise RuntimeError('The configured key is not the contract publisher.')
    if contract.functions.anchoredAt(bytes.fromhex(root_hex)).call() != 0:
        raise RuntimeError('This root is already anchored on chain.')
    fn = contract.functions.anchor(bytes.fromhex(root_hex), leaf_count)
    tx = fn.build_transaction({'from': account.address, 'nonce': w3.eth.get_transaction_count(account.address),
                               'chainId': w3.eth.chain_id})
    signed = account.sign_transaction(tx)
    h = w3.eth.send_raw_transaction(signed.raw_transaction)
    rc = w3.eth.wait_for_transaction_receipt(h, timeout=wait)
    if rc.status != 1:
        raise RuntimeError('The transaction was mined but reverted.')
    return {'chain_id': w3.eth.chain_id, 'tx_hash': h.hex() if h.hex().startswith('0x') else '0x' + h.hex(),
            'block_number': rc.blockNumber, 'contract': addr}