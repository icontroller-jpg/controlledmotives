"""
Request signing for server-to-server callers (the bank, specialists, our own back end).

Each caller holds an Ed25519 private key; we store only its public key. A request carries

    X-CM-Key-Id      which client
    X-CM-Timestamp   unix seconds (must be within 5 minutes of our clock)
    X-CM-Nonce       a fresh random string per request (we refuse to see one twice)
    X-CM-Signature   base64 Ed25519 signature over
                     "<timestamp>\\n<nonce>\\n<METHOD>\\n<path and query>\\n<sha256 hex of the raw body>"

so a captured request cannot be replayed, altered, or sent to a different path. Mutual TLS, where the bank supports it,
is layered on top at the gateway and does not replace this.
"""
import base64
import hashlib
import secrets
import time
from datetime import timedelta

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import ApiClient, RequestNonce

WINDOW_SECONDS = 300


def canonical(timestamp, nonce, method, path_and_query, body):
    return f"{timestamp}\n{nonce}\n{method.upper()}\n{path_and_query}\n{hashlib.sha256(body or b'').hexdigest()}".encode()


def new_keypair():
    """For sandbox use. Returns (private_b64, public_b64). Real callers generate their own and send us the public key."""
    priv = Ed25519PrivateKey.generate()
    raw_priv = priv.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    raw_pub = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw_priv).decode(), base64.b64encode(raw_pub).decode()


def sign_headers(private_b64, key_id, method, path_and_query, body=b"", now=None, nonce=None):
    """What a caller adds to its request. Used by the reference client and by the tests."""
    ts = str(int(now if now is not None else time.time()))
    nonce = nonce or secrets.token_hex(12)
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private_b64))
    sig = key.sign(canonical(ts, nonce, method, path_and_query, body))
    return {"X-CM-Key-Id": key_id, "X-CM-Timestamp": ts, "X-CM-Nonce": nonce, "X-CM-Signature": base64.b64encode(sig).decode()}


class SignatureError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def verify_request(headers, method, path_and_query, body):
    """Return the ApiClient for a correctly signed, fresh, never-seen request, else raise SignatureError."""
    key_id = headers.get("X-CM-Key-Id", "")
    ts, nonce, sig = headers.get("X-CM-Timestamp", ""), headers.get("X-CM-Nonce", ""), headers.get("X-CM-Signature", "")
    if not (key_id and ts and nonce and sig) or not (8 <= len(nonce) <= 64):
        raise SignatureError("signature_missing", "Signature headers are missing or malformed.")
    try:
        ts_int = int(ts)
    except ValueError:
        raise SignatureError("signature_missing", "Timestamp must be unix seconds.")
    if abs(time.time() - ts_int) > WINDOW_SECONDS:
        raise SignatureError("signature_stale", "The request timestamp is outside the 5 minute window.")
    client = ApiClient.objects.filter(key_id=key_id, is_active=True).first()
    if client is None:
        raise SignatureError("signature_invalid", "Unknown or disabled client.")
    try:
        pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(client.public_key))
        pub.verify(base64.b64decode(sig), canonical(ts, nonce, method, path_and_query, body))
    except (InvalidSignature, ValueError):
        raise SignatureError("signature_invalid", "The signature does not match.")
    # Only now spend the nonce, so unsigned junk cannot fill the table.
    try:
        with transaction.atomic():
            RequestNonce.objects.create(client=client, nonce=nonce)
    except IntegrityError:
        raise SignatureError("signature_replayed", "This request was already received.")
    RequestNonce.objects.filter(created_at__lt=timezone.now() - timedelta(seconds=WINDOW_SECONDS * 3)).delete()
    ApiClient.objects.filter(pk=client.pk).update(last_used_at=timezone.now())
    return client
