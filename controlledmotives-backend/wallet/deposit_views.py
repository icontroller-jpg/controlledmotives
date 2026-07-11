"""
wallet/deposit_views.py
-----------------------
Binance Pay + Paynow deposit endpoints.

Endpoints:
    POST /api/wallet/deposit/create/            — create a Binance Pay OR Paynow order
    GET  /api/wallet/deposit/status/             — poll order status
    POST /api/wallet/deposit/webhook/            — Binance Pay webhook (no auth)
    POST /api/wallet/deposit/paynow/webhook/     — Paynow webhook (no auth)
"""

import json
import uuid
import hmac
import hashlib
import logging
import traceback

from decimal import Decimal
from django.conf import settings
from django.utils import timezone
from datetime import timedelta
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response

import requests
from xml.etree.ElementTree import ParseError as XMLParseError
from paynow import Paynow

from .binance_pay import create_order, query_order
from .models import get_or_create_balance, AssetBalance
from .deposit_models import DepositOrder

log = logging.getLogger(__name__)

PAYNOW_MOBILE_SUBMETHODS = {"ecocash", "onemoney", "telecash"}
PAYNOW_ALL_SUBMETHODS = PAYNOW_MOBILE_SUBMETHODS | {"card"}


def _get_paynow_client():
    return Paynow(
        settings.PAYNOW_INTEGRATION_ID,
        settings.PAYNOW_INTEGRATION_KEY,
        settings.PAYNOW_RETURN_URL,
        settings.PAYNOW_RESULT_URL,
    )


def _credit_usd(order: DepositOrder):
    """Idempotent: only credits once, guarded by `credited`."""
    if order.credited:
        return
    usd_balance = get_or_create_balance(order.user, "USD")
    usd_balance.credit(order.amount_usd)
    order.status = DepositOrder.Status.PAID
    order.credited = True
    order.save(update_fields=["status", "credited", "updated_at"])
    log.info(f"Deposit credited: {order.user.username} +${order.amount_usd} ({order.method})")


# ─────────────────────────────────────────────────────────────────────────────
# 1. Create order — branches on `method`
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def deposit_create(request):
    """
    Body (Binance, default/back-compat): { amount_usd: "50.00" }
    Body (Binance, explicit):            { amount_usd: "50.00", method: "binance" }
    Body (Paynow):                       { amount_usd: "50.00", method: "paynow",
                                            submethod: "ecocash" | "onemoney" | "telecash" | "card",
                                            phone: "0771234567" }  # phone required for mobile submethods

    Returns: order data keyed the same way regardless of method — the frontend
    always polls on the returned `prepay_id`.
    """
    method = (request.data.get("method") or "binance").strip().lower()

    amount_raw = request.data.get("amount_usd", "")
    try:
        amount_usd = Decimal(str(amount_raw))
        if amount_usd < Decimal("1.00"):
            raise ValueError
    except Exception:
        return Response({"error": "Minimum deposit is $1.00"}, status=400)

    if method == "binance":
        return _create_binance_order(request, amount_usd)
    elif method == "paynow":
        return _create_paynow_order(request, amount_usd)
    else:
        return Response({"error": f"Unknown payment method '{method}'."}, status=400)


def _create_binance_order(request, amount_usd: Decimal):
    merchant_trade_no = uuid.uuid4().hex.upper()

    try:
        order_data = create_order(
            amount_usd=amount_usd,
            merchant_trade_no=merchant_trade_no,
            description="Controlled Motives deposit",
        )
    except Exception as e:
        log.error(f"Binance Pay order creation failed: {e}")
        return Response({"error": "Failed to create payment order. Try again.", "error_type": "BINANCE_ERROR"}, status=502)

    DepositOrder.objects.create(
        user=request.user,
        merchant_trade_no=merchant_trade_no,
        prepay_id=order_data.get("prepayId", ""),
        amount_usd=amount_usd,
        status=DepositOrder.Status.PENDING,
        method="binance",
    )

    return Response({
        "prepay_id":         order_data.get("prepayId"),
        "merchant_trade_no": merchant_trade_no,
        "qr_link":           order_data.get("qrcodeLink"),
        "qr_content":        order_data.get("qrContent"),
        "checkout_url":      order_data.get("checkoutUrl"),
        "expire_time":       order_data.get("expireTime"),
        "amount_usd":        str(amount_usd),
    })


def _create_paynow_order(request, amount_usd: Decimal):
    submethod = (request.data.get("submethod") or "").strip().lower()
    phone = (request.data.get("phone") or "").strip()

    if submethod not in PAYNOW_ALL_SUBMETHODS:
        return Response({"error": "Invalid submethod. Use ecocash, onemoney, telecash, or card."}, status=400)

    is_mobile = submethod in PAYNOW_MOBILE_SUBMETHODS
    if is_mobile and not phone:
        return Response({"error": "A phone number is required for mobile money."}, status=400)

    # Reuse merchant_trade_no as our universal reference — this is what the
    # frontend gets back as `prepay_id` and polls on, same as the Binance path.
    merchant_trade_no = uuid.uuid4().hex.upper()

    order = DepositOrder.objects.create(
        user=request.user,
        merchant_trade_no=merchant_trade_no,
        prepay_id=merchant_trade_no,   # unify polling key across both methods
        amount_usd=amount_usd,
        status=DepositOrder.Status.PENDING,
        method="paynow",
        submethod=submethod,
        phone=phone if is_mobile else "",
        expire_time=timezone.now() + timedelta(minutes=10),
    )

    paynow = _get_paynow_client()
    payment = paynow.create_payment(merchant_trade_no, request.user.email)
    payment.add(f"Wallet deposit ({submethod})", float(amount_usd))

    try:
        if is_mobile:
            paynow_response = paynow.send_mobile(payment, phone, submethod)
        else:
            paynow_response = paynow.send(payment)

    except requests.exceptions.Timeout:
        error_type = "PAYNOW_TIMEOUT"
        message = "Paynow did not respond in time."
    except requests.exceptions.ConnectionError:
        error_type = "PAYNOW_CONNECTION_ERROR"
        message = "Could not reach Paynow (DNS, firewall, or network egress issue on our server)."
    except requests.exceptions.HTTPError as e:
        error_type = "PAYNOW_HTTP_ERROR"
        code = e.response.status_code if e.response is not None else "?"
        message = f"Paynow returned HTTP {code}."
    except XMLParseError:
        error_type = "PAYNOW_MALFORMED_RESPONSE"
        message = (
            "Paynow returned a response we could not parse. This almost always means "
            "PAYNOW_INTEGRATION_ID or PAYNOW_INTEGRATION_KEY is wrong, or the integration "
            "is not yet activated on your Paynow dashboard."
        )
    except (AttributeError, TypeError) as e:
        error_type = "PAYNOW_SDK_MISMATCH"
        message = f"Unexpected Paynow SDK usage: {e}"
    except Exception as e:
        error_type = "PAYNOW_UNKNOWN"
        message = str(e) or e.__class__.__name__
    else:
        error_type = None
        message = None

    if error_type:
        tb = traceback.format_exc()
        log.error(f"[deposit_create/paynow] {error_type} for reference={merchant_trade_no}:\n{tb}")
        order.status = DepositOrder.Status.FAILED
        order.save(update_fields=["status"])
        error_body = {"error": message, "error_type": error_type}
        if settings.DEBUG:
            error_body["traceback"] = tb
        return Response(error_body, status=502)

    if not paynow_response.success:
        order.status = DepositOrder.Status.FAILED
        order.save(update_fields=["status"])
        return Response({
            "error": getattr(paynow_response, "error", "Paynow rejected the request."),
            "error_type": "PAYNOW_REJECTED",
        }, status=400)

    # ── Log raw SDK response attributes BEFORE we touch the model at all ──
    # This is the actual point of interest: if paynow_response.poll_url or
    # .redirect_url come back as something other than str/None, we want to
    # know before Django's ORM or DRF's renderer ever sees it.
    log.warning("========== RAW PAYNOW SDK RESPONSE ==========")
    for attr in ("success", "poll_url", "redirect_url", "error", "status"):
        val = getattr(paynow_response, attr, "<missing>")
        log.warning(f"paynow_response.{attr} = {val!r}  (type={type(val)})")
    log.warning("===============================================")

    order.poll_url = paynow_response.poll_url
    update_fields = ["poll_url"]
    if not is_mobile:
        order.redirect_url = paynow_response.redirect_url
        update_fields.append("redirect_url")
    order.save(update_fields=update_fields)

    # ── Build response payload ──
    response_data = {
        "prepay_id":         merchant_trade_no,
        "merchant_trade_no": merchant_trade_no,
        "qr_link":           None,
        "qr_content":        None,
        "redirect_url":      order.redirect_url or None,
        "expire_time":       int(order.expire_time.timestamp() * 1000) if order.expire_time else None,
        "amount_usd":        str(amount_usd),
    }

    # ── Debug logging — unconditional (DEBUG=False in prod would otherwise
    # hide this entirely). Uses log.warning so it survives typical prod log
    # levels (INFO/WARNING) even when DEBUG-level logs are filtered out.
    log.warning("========== PAYNOW RESPONSE DEBUG ==========")
    for key, value in response_data.items():
        log.warning(f"{key} = {value!r}  (type={type(value)})")
    log.warning("-------------------------------------------")
    try:
        encoded = json.dumps(response_data)
        log.warning("JSON serialization succeeded")
    except Exception as e:
        log.error("JSON serialization FAILED")
        log.error(f"Exception: {e}")
        log.error(traceback.format_exc())
        for key, value in response_data.items():
            try:
                json.dumps(value)
            except Exception as inner:
                log.error(f"OFFENDING FIELD: {key} = {value!r}  (type={type(value)})  error={inner}")
        raise
    log.warning("===========================================")

    return Response(response_data)


# ─────────────────────────────────────────────────────────────────────────────
# 2. Poll order status — now also actively checks Paynow, same as Binance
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

    if order.status == DepositOrder.Status.PENDING and order.method == "paynow" and order.poll_url:
        try:
            paynow = _get_paynow_client()
            result = paynow.check_transaction_status(order.poll_url)
            if result.paid:
                _credit_usd(order)
            elif result.status.lower() in ("cancelled", "disputed"):
                order.status = DepositOrder.Status.FAILED
                order.save(update_fields=["status"])
        except Exception as e:
            log.error(f"[deposit_status] Paynow status check failed for {prepay_id}: {e}")

    if (
        order.status == DepositOrder.Status.PENDING
        and order.expire_time
        and timezone.now() > order.expire_time
    ):
        order.status = DepositOrder.Status.EXPIRED
        order.save(update_fields=["status"])

    return Response({
        "status":     order.status,
        "amount_usd": str(order.amount_usd),
        "credited":   order.credited,
    })


# ─────────────────────────────────────────────────────────────────────────────
# 3. Binance webhook (called by Binance, no JWT auth) — unchanged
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
        return JsonResponse({"returnCode": "SUCCESS", "returnMessage": "already credited"})

    usd_balance = get_or_create_balance(order.user, "USD")
    usd_balance.credit(Decimal(str(pay_amount)))

    order.status   = DepositOrder.Status.PAID
    order.credited = True
    order.save(update_fields=["status", "credited"])

    log.info(f"Deposit credited: {order.user.username} +${pay_amount}")

    return JsonResponse({"returnCode": "SUCCESS", "returnMessage": "credited"})


# ─────────────────────────────────────────────────────────────────────────────
# 4. Paynow webhook (called by Paynow, no JWT auth)
# ─────────────────────────────────────────────────────────────────────────────

@csrf_exempt
@api_view(["POST"])
@permission_classes([AllowAny])
def paynow_webhook(request):
    """
    Paynow POSTs form-encoded data here whenever a transaction's status
    changes. Rather than trust the POST body directly, we re-check status
    against Paynow's own poll_url before crediting anything.
    """
    reference = request.data.get("reference") or request.POST.get("reference")
    if not reference:
        return Response({"error": "Missing reference."}, status=400)

    order = DepositOrder.objects.filter(merchant_trade_no=reference, method="paynow").first()
    if not order:
        return Response({"error": "Unknown order."}, status=404)

    if order.credited:
        return Response({"ok": True})  # already processed — webhook may fire more than once

    if not order.poll_url:
        return Response({"error": "Order has no poll_url."}, status=400)

    try:
        paynow = _get_paynow_client()
        result = paynow.check_transaction_status(order.poll_url)
    except Exception as e:
        log.error(f"[paynow_webhook] status check failed for {reference}: {e}")
        return Response({"error": str(e)}, status=502)

    if result.paid:
        _credit_usd(order)
    elif result.status.lower() in ("cancelled", "disputed"):
        order.status = DepositOrder.Status.FAILED
        order.save(update_fields=["status"])

    return Response({"ok": True})