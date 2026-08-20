from web3 import Web3
from django.conf import settings

_web3 = None

def get_web3():
    global _web3
    if _web3 is None:
        _web3 = Web3(Web3.HTTPProvider(settings.ETHEREUM_RPC_URL))
    return _web3


def send_eth_transaction(to_address, value_in_eth):
    """Send Ethereum transaction and return the transaction hash."""
    web3 = get_web3()
    sender_address = settings.WALLET_ADDRESS
    private_key = settings.WALLET_PRIVATE_KEY

    value_in_wei = web3.to_wei(value_in_eth, 'ether')

    txn = {
        'to': to_address,
        'value': value_in_wei,
        'gas': 21000,
        'gasPrice': web3.to_wei(50, 'gwei'),
        'nonce': web3.eth.get_transaction_count(sender_address),
        'chainId': 1,  # Ethereum Mainnet (Goerli = 5)
    }

    signed_txn = web3.eth.account.sign_transaction(txn, private_key)
    txn_hash = web3.eth.send_raw_transaction(signed_txn.raw_transaction)

    return txn_hash.hex()