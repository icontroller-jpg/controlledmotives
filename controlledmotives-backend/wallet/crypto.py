"""
wallet/crypto.py
----------------
AES-256-GCM encryption for Ethereum private keys.

Usage:
    from wallet.crypto import encrypt_key, decrypt_key

    ciphertext = encrypt_key("0xdeadbeef...")
    plaintext  = decrypt_key(ciphertext)

Environment:
    WALLET_ENCRYPTION_KEY — 32-byte hex string (64 hex chars)

Generate one with:
    python -c "import secrets; print(secrets.token_hex(32))"

NEVER commit this value. Store in .env only.
"""

import os
import base64
import secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


# --------------------------------------------------------------------------- #
#  Key loading                                                                 #
# --------------------------------------------------------------------------- #

def _load_master_key() -> bytes:
    """
    Load the 32-byte master key from the environment.
    Raises immediately if missing or malformed — fail loud, fail early.
    """
    raw = os.environ.get("WALLET_ENCRYPTION_KEY", "")
    if not raw:
        raise EnvironmentError(
            "WALLET_ENCRYPTION_KEY is not set. "
            "Generate one with: python -c \"import secrets; print(secrets.token_hex(32))\""
        )
    try:
        key = bytes.fromhex(raw)
    except ValueError:
        raise EnvironmentError("WALLET_ENCRYPTION_KEY must be a valid hex string.")
    if len(key) != 32:
        raise EnvironmentError(
            f"WALLET_ENCRYPTION_KEY must be 32 bytes (64 hex chars), got {len(key)}."
        )
    return key


# --------------------------------------------------------------------------- #
#  Encrypt / decrypt                                                           #
# --------------------------------------------------------------------------- #

def encrypt_key(private_key: str) -> str:
    """
    Encrypt a hex private key string using AES-256-GCM.

    Returns a base64-encoded string: nonce(12) + ciphertext + tag(16)
    Safe to store in a TextField.
    """
    master = _load_master_key()
    aesgcm = AESGCM(master)

    nonce = secrets.token_bytes(12)           # 96-bit nonce, random per call
    plaintext = private_key.encode("utf-8")
    ciphertext = aesgcm.encrypt(nonce, plaintext, None)  # None = no AAD

    # Pack: nonce || ciphertext+tag  then base64
    packed = nonce + ciphertext
    return base64.b64encode(packed).decode("utf-8")


def decrypt_key(encrypted: str) -> str:
    """
    Decrypt a value produced by encrypt_key().
    Returns the original private key string.

    Raises cryptography.exceptions.InvalidTag if tampered.
    """
    master = _load_master_key()
    aesgcm = AESGCM(master)

    packed = base64.b64decode(encrypted.encode("utf-8"))
    nonce      = packed[:12]
    ciphertext = packed[12:]

    plaintext = aesgcm.decrypt(nonce, ciphertext, None)
    return plaintext.decode("utf-8")


# --------------------------------------------------------------------------- #
#  Quick self-test (run: python wallet/crypto.py)                              #
# --------------------------------------------------------------------------- #

if __name__ == "__main__":
    import sys

    test_key = os.environ.get("WALLET_ENCRYPTION_KEY")
    if not test_key:
        # Use a dummy key for the self-test only
        os.environ["WALLET_ENCRYPTION_KEY"] = secrets.token_hex(32)
        print("  [test] Using temporary key (not for production)")

    sample_pk = "0x" + secrets.token_hex(32)
    encrypted = encrypt_key(sample_pk)
    decrypted = decrypt_key(encrypted)

    assert decrypted == sample_pk, "DECRYPT MISMATCH — something is wrong!"
    print("  [test] encrypt → decrypt OK")
    print(f"  [test] original : {sample_pk}")
    print(f"  [test] encrypted: {encrypted[:40]}...")

    # Tamper test
    try:
        tampered = encrypted[:-4] + "XXXX"
        decrypt_key(tampered)
        print("  [test] FAIL — tampered ciphertext was accepted!", file=sys.stderr)
        sys.exit(1)
    except Exception:
        print("  [test] tamper detection OK")

    print("\n  All checks passed.")