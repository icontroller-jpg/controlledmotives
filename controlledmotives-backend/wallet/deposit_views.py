"""
wallet/deposit_views.py
-----------------------
Binance Pay deposit endpoints.

Endpoints:
    POST /api/wallet/deposit/create/     — create a Binance Pay order
    GET  /api/wallet/deposit/status/     — poll order status
    POST /api/wallet/deposit/webhook/    — Binance Pay webhook (no auth)
"""

import json
import uuid
import hmac
import hashlib
import logging

from decimal import Decimal
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .binance_pay import create_order, query_order
from .models import get_or_create_balance, AssetBalance
from .deposit_models import DepositOrder

log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# 1. Create order
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def deposit_create(request):
    """
    Body: { amount_usd: "50.00" }
    Returns: QR code link + prepay_id for polling
    """
    amount_raw = request.data.get("amount_usd", "")

    try:
        amount_usd = Decimal(str(amount_raw))
        if amount_usd < Decimal("1.00"):
            raise ValueError
    except Exception:
        return Response({"error": "Minimum deposit is $1.00"}, status=400)

    merchant_trade_no = uuid.uuid4().hex.upper()

    try:
        order_data = create_order(
            amount_usd=amount_usd,
            merchant_trade_no=merchant_trade_no,
            description="Controlled Motives deposit",
        )
    except Exception as e:
        log.error(f"Binance Pay order creation failed: {e}")
        return Response({"error": "Failed to create payment order. Try again."}, status=502)

    # Save order to DB for webhook matching
    DepositOrder.objects.create(
        user=request.user,
        merchant_trade_no=merchant_trade_no,
        prepay_id=order_data.get("prepayId", ""),
        amount_usd=amount_usd,
        status="PENDING",
    )

    return Response({
        "prepay_id":       order_data.get("prepayId"),
        "merchant_trade_no": merchant_trade_no,
        "qr_link":         order_data.get("qrcodeLink"),
        "qr_content":      order_data.get("qrContent"),
        "checkout_url":    order_data.get("checkoutUrl"),
        "expire_time":     order_data.get("expireTime"),
        "amount_usd":      str(amount_usd),
    })


# ─────────────────────────────────────────────────────────────────────────────
# 2. Poll order status
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def deposit_status(request):
    """
    Query: ?prepay_id=...
    Returns current order status.
    """
    prepay_id = request.GET.get("prepay_id", "").strip()
    if not prepay_id:
        return Response({"error": "prepay_id is required"}, status=400)

    try:
        order = DepositOrder.objects.get(prepay_id=prepay_id, user=request.user)
    except DepositOrder.DoesNotExist:
        return Response({"error": "Order not found"}, status=404)

    return Response({
        "status":    order.status,
        "amount_usd": str(order.amount_usd),
        "credited":  order.credited,
    })


# ─────────────────────────────────────────────────────────────────────────────
# 3. Webhook (called by Binance, no JWT auth)
# ─────────────────────────────────────────────────────────────────────────────

@csrf_exempt
def deposit_webhook(request):
    """
    Binance Pay calls this when a payment completes.
    Verifies signature, credits user balance.
    """
    if request.method != "POST":
        return JsonResponse({"returnCode": "FAIL"}, status=405)

    try:
        body = json.loads(request.body)
    except Exception:
        return JsonResponse({"returnCode": "FAIL"}, status=400)

    # ── Verify Binance signature ──
    timestamp  = request.headers.get("BinancePay-Timestamp", "")
    nonce      = request.headers.get("BinancePay-Nonce", "")
    signature  = request.headers.get("BinancePay-Signature", "")
    body_str   = request.body.decode()

    payload    = f"{timestamp}\n{nonce}\n{body_str}\n"
    expected   = hmac.new(
        settings.BINANCE_PAY_SECRET_KEY.encode(),
        payload.encode(),
        hashlib.sha512,
    ).hexdigest().upper()

    if not hmac.compare_digest(expected, signature):
        log.warning("Binance Pay webhook signature mismatch")
        return JsonResponse({"returnCode": "FAIL"}, status=400)

    # ── Process payment ──
    biz_type   = body.get("bizType")
    biz_status = body.get("bizStatus")

    if biz_type != "PAY" or biz_status != "PAY_SUCCESS":
        return JsonResponse({"returnCode": "SUCCESS", "returnMessage": "ignored"})

    biz_data = json.loads(body.get("data", "{}"))
    merchant_trade_no = biz_data.get("merchantTradeNo")
    pay_amount        = biz_data.get("orderAmount")

    try:
        order = DepositOrder.objects.get(merchant_trade_no=merchant_trade_no)
    except DepositOrder.DoesNotExist:
        log.error(f"Webhook: order not found for {merchant_trade_no}")
        return JsonResponse({"returnCode": "FAIL"}, status=404)

    if order.credited:
        # Already processed — idempotent response
        return JsonResponse({"returnCode": "SUCCESS", "returnMessage": "already credited"})

    # Credit user balance
    usd_balance = get_or_create_balance(order.user, "USD")
    usd_balance.credit(Decimal(str(pay_amount)))

    order.status   = "PAID"
    order.credited = True
    order.save(update_fields=["status", "credited"])

    log.info(f"Deposit credited: {order.user.username} +${pay_amount}")

    return JsonResponse({"returnCode": "SUCCESS", "returnMessage": "credited"})