"""
wallet/binance_pay.py
---------------------
Binance Pay API integration for deposits.

Env vars needed:
    BINANCE_PAY_API_KEY        — from merchant.binance.com
    BINANCE_PAY_SECRET_KEY     — from merchant.binance.com
"""

import hmac
import hashlib
import time
import json
import random
import string
import requests
from decimal import Decimal
from django.conf import settings

BINANCE_PAY_BASE = "https://bpay.binanceapi.com"


def _nonce(n=32):
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=n))


def _sign(payload: str, secret: str) -> str:
    return hmac.new(
        secret.encode(),
        payload.encode(),
        hashlib.sha512,
    ).hexdigest().upper()


def create_order(amount_usd: Decimal, merchant_trade_no: str, description: str = "Deposit") -> dict:
    """
    Create a Binance Pay order and return the QR code + checkout URL.

    Returns:
        {
            "qrcodeLink": "...",
            "qrContent": "...",
            "checkoutUrl": "...",
            "deeplink": "...",
            "expireTime": 123456789,
            "prepayId": "...",
        }
    """
    api_key = settings.BINANCE_PAY_API_KEY
    secret_key = settings.BINANCE_PAY_SECRET_KEY

    timestamp = int(time.time() * 1000)
    nonce = _nonce()

    body = {
        "env": {
            "terminalType": "WEB",
        },
        "merchantTradeNo": merchant_trade_no,
        "orderAmount": float(round(amount_usd, 2)),
        "currency": "USDT",
        "description": description,
        "goodsDetails": [
            {
                "goodsType": "02",
                "goodsCategory": "Z000",
                "referenceGoodsId": merchant_trade_no,
                "goodsName": description,
                "goodsUnitAmount": {
                    "currency": "USDT",
                    "amount": float(round(amount_usd, 2)),
                },
            }
        ],
    }

    body_str = json.dumps(body, separators=(',', ':'))
    payload = f"{timestamp}\n{nonce}\n{body_str}\n"
    signature = _sign(payload, secret_key)

    headers = {
        "Content-Type": "application/json",
        "BinancePay-Timestamp": str(timestamp),
        "BinancePay-Nonce": nonce,
        "BinancePay-Certificate-SN": api_key,
        "BinancePay-Signature": signature,
    }

    res = requests.post(
        f"{BINANCE_PAY_BASE}/binancepay/openapi/v2/order",
        headers=headers,
        data=body_str,
        timeout=15,
    )
    res.raise_for_status()
    data = res.json()

    if data.get("status") != "SUCCESS":
        raise Exception(data.get("errorMessage", "Binance Pay order failed"))

    return data["data"]


def query_order(prepay_id: str) -> dict:
    """Query the status of a Binance Pay order."""
    api_key = settings.BINANCE_PAY_API_KEY
    secret_key = settings.BINANCE_PAY_SECRET_KEY

    timestamp = int(time.time() * 1000)
    nonce = _nonce()

    body = json.dumps({"prepayId": prepay_id}, separators=(',', ':'))
    payload = f"{timestamp}\n{nonce}\n{body}\n"
    signature = _sign(payload, secret_key)

    headers = {
        "Content-Type": "application/json",
        "BinancePay-Timestamp": str(timestamp),
        "BinancePay-Nonce": nonce,
        "BinancePay-Certificate-SN": api_key,
        "BinancePay-Signature": signature,
    }

    res = requests.post(
        f"{BINANCE_PAY_BASE}/binancepay/openapi/v2/order/query",
        headers=headers,
        data=body,
        timeout=15,
    )
    res.raise_for_status()
    return res.json()