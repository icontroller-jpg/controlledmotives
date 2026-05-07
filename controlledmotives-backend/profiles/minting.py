import requests
import time
import os
from django.conf import settings
from web3 import Web3
from eth_account import Account
from datetime import datetime, timezone


# ── Pinata ────────────────────────────────────────────────────────────────────
PINATA_FILE_URL = "https://api.pinata.cloud/pinning/pinFileToIPFS"
PINATA_JSON_URL = "https://api.pinata.cloud/pinning/pinJSONToIPFS"


def pin_image_to_ipfs(image_file):
    """Pin artwork image to IPFS via Pinata, return gateway URL."""
    jwt = getattr(settings, 'PINATA_JWT', None)
    if not jwt:
        raise Exception("PINATA_JWT is not set in environment variables")
    if len(jwt) < 50:
        raise Exception(f"PINATA_JWT looks invalid — only {len(jwt)} characters")

    headers = {"Authorization": f"Bearer {jwt}"}
    image_file.seek(0)
    files = {"file": (image_file.name, image_file, image_file.content_type)}

    res = requests.post(PINATA_FILE_URL, headers=headers, files=files, timeout=30)
    res.raise_for_status()

    ipfs_hash = res.json()["IpfsHash"]
    print(f"[Pinata] Image pinned: {ipfs_hash}")
    return f"https://gateway.pinata.cloud/ipfs/{ipfs_hash}"


def pin_metadata_to_ipfs(title, description, image_url, artist_username, art_type):
    """Pin NFT metadata JSON to IPFS, return tokenURI."""
    jwt = getattr(settings, 'PINATA_JWT', None)
    if not jwt:
        raise Exception("PINATA_JWT is not set in environment variables")

    metadata = {
        "name":         title,
        "description":  description or "",
        "image":        image_url,
        "external_url": getattr(settings, 'FRONTEND_URL', 'https://controlledmotives-jpg.onrender.com'),
        "attributes": [
            {"trait_type": "Artist",    "value": artist_username},
            {"trait_type": "Art Type",  "value": art_type},
            {"trait_type": "Platform",  "value": "Controlled Motives"},
            {"trait_type": "Mint Date", "value": datetime.now(timezone.utc).isoformat()},
        ],
    }
    headers = {
        "Authorization": f"Bearer {jwt}",
        "Content-Type":  "application/json",
    }
    body = {
        "pinataContent":  metadata,
        "pinataMetadata": {"name": f"{title}_metadata.json"},
    }

    res = requests.post(PINATA_JSON_URL, headers=headers, json=body, timeout=30)
    res.raise_for_status()

    ipfs_hash = res.json()["IpfsHash"]
    print(f"[Pinata] Metadata pinned: {ipfs_hash}")
    return f"https://gateway.pinata.cloud/ipfs/{ipfs_hash}"


# ── Lazy mint voucher (zero gas — signed off-chain) ───────────────────────────
def create_lazy_voucher(token_uri, artist_wallet, min_price_eth, nonce):
    """
    Signs a voucher off-chain — zero gas cost.
    Stored in DB. Only mints on-chain when collector buys.
    """
    min_price_wei = Web3.to_wei(float(min_price_eth), 'ether')

    private_key = getattr(settings, 'PLATFORM_WALLET_PRIVATE_KEY', None)
    if not private_key:
        raise Exception("PLATFORM_WALLET_PRIVATE_KEY not set")
    if not private_key.startswith('0x'):
        private_key = '0x' + private_key

    contract_address = getattr(settings, 'NFT_CONTRACT_ADDRESS', None)
    if not contract_address:
        raise Exception("NFT_CONTRACT_ADDRESS not set")

    structured_data = {
        "domain": {
            "name":              "ControlledMotivesNFT",
            "version":           "1",
            "chainId":           11155111,  # Sepolia
            "verifyingContract": contract_address,
        },
        "types": {
            "NFTVoucher": [
                {"name": "artist",   "type": "address"},
                {"name": "tokenURI", "type": "string"},
                {"name": "minPrice", "type": "uint256"},
                {"name": "nonce",    "type": "uint256"},
            ]
        },
        "primaryType": "NFTVoucher",
        "message": {
            "artist":   artist_wallet,
            "tokenURI": token_uri,
            "minPrice": min_price_wei,
            "nonce":    nonce,
        }
    }

    signed = Account.sign_typed_data(
        private_key,
        full_message=structured_data,
    )

    print(f"[Voucher] Signed for artist: {artist_wallet} | nonce: {nonce}")

    return {
        "artist":    artist_wallet,
        "tokenURI":  token_uri,
        "minPrice":  str(min_price_wei),
        "nonce":     nonce,
        "signature": signed.signature.hex(),
    }


# ── Contract ABI ──────────────────────────────────────────────────────────────
NFT_ABI = [
    {
        "inputs": [
            {"internalType": "address", "name": "to",       "type": "address"},
            {"internalType": "string",  "name": "tokenURI", "type": "string"}
        ],
        "name": "mintNFT",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True,  "internalType": "address", "name": "to",       "type": "address"},
            {"indexed": True,  "internalType": "uint256", "name": "tokenId",  "type": "uint256"},
            {"indexed": False, "internalType": "string",  "name": "tokenURI", "type": "string"},
        ],
        "name": "NFTMinted",
        "type": "event",
    },
    {
        "inputs": [],
        "name": "totalMinted",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function",
    },
    # redeemVoucher — called by frontend when collector buys
    {
        "inputs": [
            {
                "components": [
                    {"internalType": "address", "name": "artist",   "type": "address"},
                    {"internalType": "string",  "name": "tokenURI", "type": "string"},
                    {"internalType": "uint256", "name": "minPrice", "type": "uint256"},
                    {"internalType": "uint256", "name": "nonce",    "type": "uint256"},
                    {"internalType": "bytes",   "name": "signature","type": "bytes"},
                ],
                "internalType": "tuple",
                "name": "voucher",
                "type": "tuple",
            }
        ],
        "name": "redeemVoucher",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "payable",
        "type": "function",
    },
]


# ── Direct mint (platform curated pieces only) ────────────────────────────────
def mint_nft(token_uri, recipient_address=None):
    """
    Directly mints an NFT on-chain via platform wallet.
    Use for curated/featured pieces only.
    For regular artist uploads use create_lazy_voucher() instead.
    """
    print("[DEBUG] INFURA keys:", [k for k in os.environ if 'INFURA' in k])

    required = {
        'INFURA_WSS_URL':              getattr(settings, 'INFURA_WSS_URL', None),
        'NFT_CONTRACT_ADDRESS':        getattr(settings, 'NFT_CONTRACT_ADDRESS', None),
        'PLATFORM_WALLET_ADDRESS':     getattr(settings, 'PLATFORM_WALLET_ADDRESS', None),
        'PLATFORM_WALLET_PRIVATE_KEY': getattr(settings, 'PLATFORM_WALLET_PRIVATE_KEY', None),
    }
    missing = [k for k, v in required.items() if not v]
    if missing:
        raise Exception(f"Missing environment variables: {', '.join(missing)}")

    # Convert wss:// → https:// for HTTP provider
    wss_url  = required['INFURA_WSS_URL']
    http_url = wss_url.replace("wss://", "https://").replace("/ws/v3/", "/v3/")

    print(f"[Mint] Connecting via HTTP: {http_url}")
    w3 = Web3(Web3.HTTPProvider(http_url))

    if not w3.is_connected():
        raise Exception("Could not connect to Sepolia via Infura — check INFURA_WSS_URL")

    print(f"[Mint] Connected — block {w3.eth.block_number}")

    contract_address = Web3.to_checksum_address(required['NFT_CONTRACT_ADDRESS'])
    platform_wallet  = Web3.to_checksum_address(required['PLATFORM_WALLET_ADDRESS'])
    private_key      = required['PLATFORM_WALLET_PRIVATE_KEY']

    if not private_key.startswith('0x'):
        private_key = '0x' + private_key

    mint_to  = Web3.to_checksum_address(recipient_address) \
               if recipient_address else platform_wallet

    print(f"[Mint] To: {mint_to} | Contract: {contract_address}")

    contract = w3.eth.contract(address=contract_address, abi=NFT_ABI)
    nonce    = w3.eth.get_transaction_count(platform_wallet)

    tx = contract.functions.mintNFT(mint_to, token_uri).build_transaction({
        "from":     platform_wallet,
        "nonce":    nonce,
        "gas":      300000,
        "gasPrice": w3.eth.gas_price,
        "chainId":  11155111,
    })

    signed  = w3.eth.account.sign_transaction(tx, private_key=private_key)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)

    print(f"[Mint] TX sent: {tx_hash.hex()} — waiting...")

    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)

    if receipt.status != 1:
        raise Exception(f"Transaction failed — receipt: {receipt}")

    print(f"[Mint] ✅ Minted! Block: {receipt.blockNumber}")

    # Extract tokenId from NFTMinted event
    token_id = None
    try:
        logs = contract.events.NFTMinted().process_receipt(receipt)
        if logs:
            token_id = str(logs[0]["args"]["tokenId"])
            print(f"[Mint] Token ID (event): {token_id}")
    except Exception:
        pass

    if token_id is None and receipt.logs:
        try:
            token_id = str(int(receipt.logs[0]["topics"][-1].hex(), 16))
            print(f"[Mint] Token ID (topics): {token_id}")
        except Exception:
            pass

    return {
        "tx_hash":          tx_hash.hex(),
        "token_id":         token_id,
        "contract_address": required['NFT_CONTRACT_ADDRESS'],
        "token_uri":        token_uri,
    }