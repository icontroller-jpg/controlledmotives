"""
wallet/binance.py
------------------
Public market data (unchanged) + authenticated spot/treasury operations:
convert fiat-pegged balance -> USDT, and withdraw USDT on-chain to the
Indian exchange / liquidity partner's deposit address.

Requires BINANCE_API_KEY / BINANCE_API_SECRET (a real API key created on
binance.com with "Enable Spot & Margin Trading" + "Enable Withdrawals"
permissions — NOT the Binance Pay merchant key used elsewhere in this app).
"""

import os
import hmac
import hashlib
import time
import logging
from decimal import Decimal
from urllib.parse import urlencode

import requests
from django.conf import settings

log = logging.getLogger(__name__)

BINANCE_BASE_URL = "https://api.binance.com"

def _get_proxy():
    host = os.environ.get('BINANCE_PROXY_HOST', '')
    port = os.environ.get('BINANCE_PROXY_PORT', '3128')
    username = os.environ.get('BINANCE_PROXY_USERNAME', '')
    password = os.environ.get('BINANCE_PROXY_PASSWORD', '')

    # TEMPORARY DIAGNOSTIC — remove once the proxy is confirmed working.
    # Deliberately omits the password.
    log.warning(
        "[binance_diag] proxy env check — host=%r port=%r username=%r password_set=%s",
        host, port, username, bool(password),
    )

    if not all([host, port, username, password]):
        return None

    proxy_url = f"http://{username}:{password}@{host}:{port}"

    return {
        "http": proxy_url,
        "https": proxy_url,
    }


# ─────────────────────────────────────────────────────────────────────────
# TEMPORARY DIAGNOSTIC — remove once the -2015 IP mismatch is resolved.
# Logs the IP the proxy is actually egressing from, so it shows up in
# Render's log stream right next to any Binance auth error.
# ─────────────────────────────────────────────────────────────────────────
def _log_proxy_egress_ip():
    try:
        resp = requests.get("https://api.ipify.org", proxies=_get_proxy(), timeout=10)
        log.warning("[binance_diag] proxy egress IP: %s", resp.text)
    except Exception as e:
        log.warning("[binance_diag] failed to check proxy egress IP: %s", e)


def get_market_price(symbol="ETHUSDT"):
    url = "https://api.binance.com/api/v3/ticker/price"
    response = requests.get(
        url,
        params={"symbol": symbol},
        proxies=_get_proxy(),
        timeout=10,
    )
    response.raise_for_status()
    return float(response.json()["price"])


# alias for backward compatibility
get_quote = get_market_price


# ─────────────────────────────────────────────────────────────────────────
# Authenticated request helper
# ─────────────────────────────────────────────────────────────────────────

def _signed_request(method: str, path: str, params: dict | None = None, timeout: int = 15) -> dict:
    """
    Signs and sends an authenticated Binance request (SPOT/SAPI style:
    HMAC-SHA256 over the query string, key in header).
    Raises requests.HTTPError on non-2xx — callers should catch and
    translate into their own error_type, same pattern as binance_pay.py.
    """
    api_key = settings.BINANCE_API_KEY
    api_secret = settings.BINANCE_API_SECRET
    if not api_key or not api_secret:
        raise RuntimeError("BINANCE_API_KEY / BINANCE_API_SECRET are not configured.")

    # TEMPORARY — see _log_proxy_egress_ip() above. Remove this line once
    # the -2015 IP mismatch is confirmed resolved.
    _log_proxy_egress_ip()

    params = dict(params or {})
    params["timestamp"] = int(time.time() * 1000)
    params.setdefault("recvWindow", 10000)

    query = urlencode(params, doseq=True)
    signature = hmac.new(api_secret.encode(), query.encode(), hashlib.sha256).hexdigest()
    query = f"{query}&signature={signature}"

    url = f"{BINANCE_BASE_URL}{path}?{query}"
    headers = {"X-MBX-APIKEY": api_key}

    resp = requests.request(
        method,
        url,
        headers=headers,
        proxies=_get_proxy(),
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()


# ─────────────────────────────────────────────────────────────────────────
# Convert: fiat-pegged asset (already sitting in the Binance account,
# from the ZW wire) -> USDT. Two-step: quote, then accept before it expires.
# ─────────────────────────────────────────────────────────────────────────

def get_convert_quote(from_asset: str, to_asset: str, amount: Decimal) -> dict:
    """
    Returns:
        {"quoteId": "...", "ratio": "...", "toAmount": "...", "validTimestamp": ...}
    quoteId is single-use and expires in ~10s — accept it immediately.
    """
    data = _signed_request("POST", "/sapi/v1/convert/getQuote", {
        "fromAsset": from_asset,
        "toAsset": to_asset,
        "fromAmount": str(amount),
    })
    return data


def accept_convert_quote(quote_id: str) -> dict:
    """
    Returns:
        {"orderId": "...", "createTime": ..., "orderStatus": "SUCCESS" | "PROCESS" | "FAIL"}
    """
    return _signed_request("POST", "/sapi/v1/convert/acceptQuote", {"quoteId": quote_id})


def get_convert_order_status(order_id: str) -> dict:
    return _signed_request("GET", "/sapi/v1/convert/orderStatus", {"orderId": order_id})


# ─────────────────────────────────────────────────────────────────────────
# Withdraw: USDT -> Indian exchange / liquidity partner's deposit address
# ─────────────────────────────────────────────────────────────────────────

def withdraw_usdt(address: str, amount: Decimal, network: str = "TRX", address_tag: str = "") -> dict:
    """
    network: the chain the Indian exchange's deposit address expects
             (e.g. "TRX" for Tron/TRC20 — cheapest/fastest for USDT — or
             "BSC", "ETH", "MATIC". Confirm with the receiving exchange
             which network their deposit address supports before calling.
    Returns:
        {"id": "<binance withdraw id>"}
    """
    params = {
        "coin": "USDT",
        "address": address,
        "amount": str(amount),
        "network": network,
    }
    if address_tag:
        params["addressTag"] = address_tag
    return _signed_request("POST", "/sapi/v1/capital/withdraw/apply", params)


def get_withdraw_history(coin: str = "USDT", limit: int = 20) -> list:
    """
    Each entry includes: id, amount, status (0=email sent,1=cancelled,
    2=awaiting approval,3=rejected,4=processing,5=failure,6=completed),
    txId, network.
    """
    return _signed_request("GET", "/sapi/v1/capital/withdraw/history", {
        "coin": coin,
        "limit": limit,
    })


def get_account_balances() -> dict:
    """Spot account snapshot — useful for the treasury dashboard."""
    data = _signed_request("GET", "/api/v3/account", {})
    balances = {b["asset"]: b for b in data.get("balances", []) if float(b["free"]) > 0 or float(b["locked"]) > 0}

    # TEMPORARY DIAGNOSTIC — remove once you've confirmed the actual asset
    # codes sitting in the account (e.g. to find the right `fromAsset` for
    # Convert). Logs asset codes + free/locked amounts, nothing else.
    log.warning(
        "[binance_diag] account balances: %s",
        {asset: {"free": b["free"], "locked": b["locked"]} for asset, b in balances.items()},
    )

    return balances