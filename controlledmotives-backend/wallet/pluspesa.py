"""
wallet/pluspesa.py
------------------
Thin client for PlusPesa Collections (Tanzanian mobile money:
M-Pesa, Tigo Pesa, Airtel Money, Halopesa, Azampesa).
Docs: https://docs.pluspesa.com/

Flow:
    1. create_collection(...)  -> customer gets a USSD prompt to enter their PIN
    2. PlusPesa POSTs the result to our webhook, and/or we poll
       get_collection_status(reference)

Settings used:
    PLUSPESA_BASE_URL            default https://app.pluspesa.com/api/v1
    PLUSPESA_PUBLIC_KEY / PLUSPESA_SECRET_KEY
    PLUSPESA_CALLBACK_SECRET     optional; enables X-PlusPesa-Signature checks
    PLUSPESA_USD_TZS_RATE        TZS per 1 USD, e.g. "2600"
"""

import hashlib
import hmac
import logging
import re
from decimal import Decimal, ROUND_CEILING

import requests
from django.conf import settings

log = logging.getLogger(__name__)

TIMEOUT = (5, 25)  # connect, read (seconds)


class PlusPesaError(Exception):
    """Raised for any failure talking to PlusPesa. `message` is safe to show."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.message = message
        self.status = status


# ── helpers ──────────────────────────────────────────────────────────────────

def is_configured():
    return bool(
        getattr(settings, "PLUSPESA_PUBLIC_KEY", "")
        and getattr(settings, "PLUSPESA_SECRET_KEY", "")
    )


def normalize_tz_phone(raw):
    """
    Accepts 07xxxxxxxx, 7xxxxxxxx, 2557xxxxxxxx or +2557xxxxxxxx and returns
    2557xxxxxxxx. Raises ValueError for anything else.
    """
    d = re.sub(r"\D", "", str(raw or ""))
    # Mobile numbers only: they start 06x / 07x (local) i.e. 6 or 7 after the 0 / 255.
    if len(d) == 12 and d.startswith("255") and d[3] in "67":
        return d
    if len(d) == 10 and d.startswith("0") and d[1] in "67":
        return "255" + d[1:]
    if len(d) == 9 and d[0] in "67":
        return "255" + d
    raise ValueError("Enter a valid Tanzanian mobile number, e.g. 0712 345 678.")


def usd_to_tzs(amount_usd):
    """Whole shillings (PlusPesa wants an integer), rounded up."""
    try:
        rate = Decimal(str(getattr(settings, "PLUSPESA_USD_TZS_RATE", "") or "0"))
    except Exception:
        rate = Decimal("0")
    if rate <= 0:
        raise PlusPesaError("Shilling payments are not available right now.")
    return int((Decimal(str(amount_usd)) * rate).to_integral_value(rounding=ROUND_CEILING))


def verify_signature(raw_body: bytes, signature: str) -> bool:
    """HMAC-SHA256 of the raw body with PLUSPESA_CALLBACK_SECRET (hex)."""
    secret = getattr(settings, "PLUSPESA_CALLBACK_SECRET", "") or ""
    if not secret or not signature:
        return False
    sig = signature.strip()
    if sig.lower().startswith("sha256="):
        sig = sig[7:]
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.lower(), sig.lower())


def _headers():
    return {
        "X-Public-Key": settings.PLUSPESA_PUBLIC_KEY,
        "X-Secret-Key": settings.PLUSPESA_SECRET_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _base():
    return getattr(settings, "PLUSPESA_BASE_URL", "https://app.pluspesa.com/api/v1").rstrip("/")


def _unwrap(resp):
    """Parse a PlusPesa response and return its `data` object (or raise)."""
    try:
        payload = resp.json()
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}

    message = payload.get("message")

    if resp.status_code == 401:
        log.error("[pluspesa] 401 from PlusPesa: check PLUSPESA_PUBLIC_KEY / PLUSPESA_SECRET_KEY")
        raise PlusPesaError("Payment provider rejected our credentials.", 401)
    if resp.status_code in (400, 422):
        raise PlusPesaError(
            message or "That number isn't on a supported network "
                       "(M-Pesa, Tigo Pesa, Airtel Money, Halopesa, Azampesa).",
            resp.status_code,
        )
    if resp.status_code == 404:
        raise PlusPesaError("Payment not found.", 404)
    if resp.status_code != 200 or payload.get("success") is False:
        log.error("[pluspesa] unexpected response %s: %s", resp.status_code, str(payload)[:300])
        raise PlusPesaError(message or "Payment provider error. Try again.", resp.status_code)

    data = payload.get("data")
    return data if isinstance(data, dict) else payload


# ── API calls ────────────────────────────────────────────────────────────────

def create_collection(*, phone, amount_tzs, external_id,
                      customer_name=None, customer_email=None, callback_url=None):
    """
    Start a collection. Returns the `data` dict: uuid, reference, status
    ("processing"), amount, currency, provider, external_id.
    """
    body = {
        "account_number": phone,
        "amount": int(amount_tzs),
        "currency": "TZS",
        "external_id": external_id,
    }
    if customer_name:
        body["customer_name"] = customer_name
    if customer_email:
        body["customer_email"] = customer_email
    if callback_url:
        body["callback_url"] = callback_url

    try:
        resp = requests.post(f"{_base()}/collections", json=body, headers=_headers(), timeout=TIMEOUT)
    except requests.exceptions.Timeout:
        raise PlusPesaError("The payment provider did not respond in time. Try again.")
    except requests.exceptions.RequestException:
        raise PlusPesaError("Could not reach the payment provider. Try again.")
    return _unwrap(resp)


def get_collection_status(reference):
    """
    Fallback / verification lookup by `reference` (col_...), never the uuid.
    The returned dict has a lowercase `status`: processing | success | failed.
    """
    try:
        resp = requests.get(
            f"{_base()}/collections/{reference}/status",
            headers=_headers(), timeout=TIMEOUT,
        )
    except requests.exceptions.RequestException as e:
        raise PlusPesaError(f"Could not reach the payment provider ({e.__class__.__name__}).")
    return _unwrap(resp)