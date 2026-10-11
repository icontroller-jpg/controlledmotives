"""
wallet/deposit_views.py
-----------------------
Binance Pay + Paynow + PlusPesa deposit endpoints.

Endpoints:
    POST /api/wallet/deposit/create/              — create a Binance Pay, Paynow or PlusPesa order
    GET  /api/wallet/deposit/status/               — poll order status
    POST /api/wallet/deposit/webhook/              — Binance Pay webhook (no auth)
    POST /api/wallet/deposit/paynow/webhook/       — Paynow webhook (no auth)
    POST /api/wallet/deposit/pluspesa/webhook/     — PlusPesa webhook (no auth)

Binance Pay deposits are switched off unless settings.BINANCE_PAY_ENABLED is True
(its webhook stays live so any order already in flight can still be credited).
"""

import json
import uuid
import hmac
import hashlib
import logging
import traceback

from decimal import Decimal
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from datetime import timedelta
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse

from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes, throttle_classes,
)
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response

import requests
from xml.etree.ElementTree import ParseError as XMLParseError
from paynow import Paynow

from .binance_pay import create_order, query_order
from .models import get_or_create_balance, AssetBalance
from .deposit_models import DepositOrder
from .pluspesa import (
    PlusPesaError, create_collection, get_collection_status,
    is_configured as pluspesa_configured, normalize_tz_phone,
    usd_to_tzs, verify_signature as pluspesa_verify_signature,
)

log = logging.getLogger(__name__)

PAYNOW_MOBILE_SUBMETHODS = {"ecocash", "onemoney", "telecash"}
PAYNOW_ALL_SUBMETHODS = PAYNOW_MOBILE_SUBMETHODS | {"card"}


def _safe_str(value, default=None):
    """
    Coerce any value coming from an external SDK (Paynow, Binance, etc.)
    into something guaranteed JSON-serializable: a str, or `default`.

    This exists because third-party SDKs occasionally return unset
    attributes as a class/type, a descriptor, or some other non-instance
    object instead of a plain string or None — and that silently corrupts
    the DB and crashes DRF's renderer far away from where the bad value
    actually originated. Guard at the boundary, not after the fact.
    """
    if value is None:
        return default
    if isinstance(value, type):
        # A raw class leaked through — never let this reach the DB or JSON.
        log.error(f"_safe_str received a raw type/class: {value!r} — coercing to default.")
        return default
    if isinstance(value, str):
        return value or default
    # Anything else (int, object with __str__, etc.) — stringify defensively.
    try:
        return str(value)
    except Exception:
        return default


def _get_paynow_client():
    return Paynow(
        settings.PAYNOW_INTEGRATION_ID,
        settings.PAYNOW_INTEGRATION_KEY,
        settings.PAYNOW_RETURN_URL,
        settings.PAYNOW_RESULT_URL,
    )


def _credit_usd(order: DepositOrder):
    """
    Idempotent: only credits once. The row is locked, so the webhook and the
    frontend's status poll can't both credit the same deposit if they land at
    the same moment (mobile money has both paths running).
    """
    with transaction.atomic():
        locked = DepositOrder.objects.select_for_update().get(pk=order.pk)
        if locked.credited:
            order.status = locked.status
            order.credited = True
            return
        usd_balance = get_or_create_balance(locked.user, "USD")
        usd_balance.credit(locked.amount_usd)
        locked.status = DepositOrder.Status.PAID
        locked.credited = True
        locked.save(update_fields=["status", "credited", "updated_at"])
        order.status = locked.status
        order.credited = True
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
    Body (PlusPesa):                     { amount_usd: "50.00", method: "pluspesa",
                                            submethod: "tz_mobile", phone: "0712345678" }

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
        if not getattr(settings, "BINANCE_PAY_ENABLED", False):
            return Response({"error": "Binance Pay deposits are currently unavailable."}, status=400)
        return _create_binance_order(request, amount_usd)
    elif method == "paynow":
        return _create_paynow_order(request, amount_usd)
    elif method == "pluspesa":
        return _create_pluspesa_order(request, amount_usd)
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

    # NOTE: while this integration is still in Paynow's test mode, authemail
    # MUST match your Paynow merchant login email or you won't be able to
    # complete a test transaction at all (see Paynow's test mode docs).
    # Once Paynow has approved this integration as live, switch back to
    # request.user.email — the merchant-email restriction is test-mode only.
    auth_email = getattr(settings, "PAYNOW_MERCHANT_LOGIN_EMAIL", None) or request.user.email

    payment = paynow.create_payment(merchant_trade_no, auth_email)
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
        # Note: this package actually parses key=value query-string style
        # responses (via urllib.parse.parse_qs), never XML — this branch is
        # effectively dead code for this SDK, but harmless to leave in.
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
        # The installed `paynow` package has a bug where `.error` is never
        # actually set on a failed InitResponse (an early `return` in its
        # __init__ makes the line that sets `.error` unreachable). The raw
        # response dict from Paynow IS always stored as `.data` though —
        # that's where the real rejection reason lives.
        raw = getattr(paynow_response, "data", None)
        raw = raw if isinstance(raw, dict) else {}

        rejection_reason = _safe_str(raw.get("error")) or _safe_str(raw.get("status")) \
            or "Paynow rejected the request."

        log.error(
            f"[deposit_create/paynow] Paynow rejected reference={merchant_trade_no}: "
            f"{rejection_reason} (full raw response: {raw})"
        )

        order.status = DepositOrder.Status.FAILED
        order.save(update_fields=["status"])

        error_body = {"error": rejection_reason, "error_type": "PAYNOW_REJECTED"}
        if settings.DEBUG:
            error_body["raw_paynow_response"] = raw
        return Response(error_body, status=400)

    # ── Neutralize the SDK response at the boundary. Whatever the `paynow`
    # package hands back — a proper string, None, a class, a weird object —
    # only a plain str or None ever gets past this point. ──
    safe_poll_url     = _safe_str(getattr(paynow_response, "poll_url", None), default="")
    safe_redirect_url = _safe_str(getattr(paynow_response, "redirect_url", None), default="")

    order.poll_url = safe_poll_url
    update_fields = ["poll_url"]
    if not is_mobile:
        order.redirect_url = safe_redirect_url
        update_fields.append("redirect_url")
    order.save(update_fields=update_fields)

    # ── Build response payload — every value here is already a guaranteed
    # JSON-safe primitive (str, int, or None), so this can never fail to
    # serialize regardless of what the SDK returned upstream. ──
    response_data = {
        "prepay_id":         merchant_trade_no,
        "merchant_trade_no": merchant_trade_no,
        "qr_link":           None,
        "qr_content":        None,
        "redirect_url":      order.redirect_url or None,
        "expire_time":       int(order.expire_time.timestamp() * 1000) if order.expire_time else None,
        "amount_usd":        str(amount_usd),
    }

    log.info(f"[deposit_create/paynow] order created reference={merchant_trade_no} "
              f"submethod={submethod} poll_url_set={bool(safe_poll_url)} "
              f"redirect_url_set={bool(safe_redirect_url)}")

    # ── Belt-and-suspenders: even though every field above is already a
    # primitive, verify serializability explicitly and fail loudly-but-
    # gracefully (502 with a clear error) rather than an unhandled 500,
    # in case a future edit reintroduces a non-primitive value here. ──
    try:
        json.dumps(response_data)
    except Exception as e:
        log.error(f"[deposit_create/paynow] response_data failed to serialize "
                   f"for reference={merchant_trade_no}: {e}\n{response_data!r}")
        return Response(
            {"error": "Order was created but the response could not be built. "
                      "Check status via prepay_id.",
             "error_type": "PAYNOW_RESPONSE_BUILD_FAILED",
             "prepay_id": merchant_trade_no},
            status=502,
        )

    return Response(response_data)


def _create_pluspesa_order(request, amount_usd: Decimal):
    """
    Tanzanian mobile money via PlusPesa. The customer is charged in TZS at
    settings.PLUSPESA_USD_TZS_RATE; their wallet is credited `amount_usd`.
    The PlusPesa collection `reference` is kept in `poll_url`.
    """
    if not pluspesa_configured():
        log.error("[deposit_create/pluspesa] PLUSPESA_PUBLIC_KEY / PLUSPESA_SECRET_KEY not set")
        return Response({"error": "Shilling payments are not available right now."}, status=503)

    try:
        phone = normalize_tz_phone(request.data.get("phone"))
    except ValueError as e:
        return Response({"error": str(e)}, status=400)

    try:
        amount_tzs = usd_to_tzs(amount_usd)
    except PlusPesaError as e:
        log.error("[deposit_create/pluspesa] %s (is PLUSPESA_USD_TZS_RATE set?)", e.message)
        return Response({"error": e.message}, status=503)

    merchant_trade_no = uuid.uuid4().hex.upper()
    ttl = int(getattr(settings, "PLUSPESA_PROMPT_TTL_SECONDS", 300))

    order = DepositOrder.objects.create(
        user=request.user,
        merchant_trade_no=merchant_trade_no,
        prepay_id=merchant_trade_no,   # same polling key as the other methods
        amount_usd=amount_usd,
        status=DepositOrder.Status.PENDING,
        method="pluspesa",
        submethod="mobile",
        phone=phone,
        expire_time=timezone.now() + timedelta(seconds=ttl),
    )

    try:
        data = create_collection(
            phone=phone,
            amount_tzs=amount_tzs,
            external_id=merchant_trade_no,
            customer_name=request.user.get_full_name() or request.user.username,
            customer_email=request.user.email or None,
            callback_url=getattr(settings, "PLUSPESA_CALLBACK_URL", None) or None,
        )
    except PlusPesaError as e:
        log.error(f"[deposit_create/pluspesa] failed for {merchant_trade_no}: {e.message}")
        order.status = DepositOrder.Status.FAILED
        order.save(update_fields=["status"])
        return Response(
            {"error": e.message, "error_type": "PLUSPESA_ERROR"},
            status=400 if e.status in (400, 422) else 502,
        )

    reference = _safe_str(data.get("reference"), default="")
    if not reference:
        log.error(f"[deposit_create/pluspesa] no reference in response for {merchant_trade_no}: {data!r}")
        order.status = DepositOrder.Status.FAILED
        order.save(update_fields=["status"])
        return Response({"error": "Payment provider returned an unexpected response.",
                         "error_type": "PLUSPESA_BAD_RESPONSE"}, status=502)

    order.poll_url = reference
    order.save(update_fields=["poll_url"])

    log.info(
        f"[deposit_create/pluspesa] order={merchant_trade_no} reference={reference} "
        f"usd={amount_usd} tzs={amount_tzs} provider={data.get('provider')}"
    )

    return Response({
        "prepay_id":         merchant_trade_no,
        "merchant_trade_no": merchant_trade_no,
        "qr_link":           None,
        "qr_content":        None,
        "redirect_url":      None,
        "expire_time":       int(order.expire_time.timestamp() * 1000),
        "amount_usd":        str(amount_usd),
        "amount_local":      amount_tzs,
        "local_currency":    "TZS",
    })


def _sync_pluspesa_order(order: DepositOrder, throttle=True):
    """
    Ask PlusPesa what happened to this collection and apply it. Safe to call
    repeatedly. The frontend polls every 3s, but PlusPesa asks for ~5s before
    the first status check, so lookups are rate-limited per order.

    Returns True if PlusPesa was asked and its answer applied, False if the
    lookup failed or couldn't be trusted, None if skipped by the rate limit.
    """
    if not order.poll_url:
        return False
    if throttle:
        created = getattr(order, "created_at", None)
        if created and (timezone.now() - created).total_seconds() < 5:
            return None
        if not cache.add(f"pluspesa:sync:{order.pk}", 1, 6):
            return None

    try:
        data = get_collection_status(order.poll_url)
    except PlusPesaError as e:
        log.error(f"[pluspesa] status check failed for {order.merchant_trade_no}: {e.message}")
        return False

    external_id = str(data.get("external_id") or order.merchant_trade_no)
    if external_id != order.merchant_trade_no:
        log.error(f"[pluspesa] external_id mismatch for {order.merchant_trade_no}: {external_id}")
        return False

    status = str(data.get("status") or "").lower()
    if status == "success":
        _credit_usd(order)
    elif status == "failed" and order.status == DepositOrder.Status.PENDING:
        order.status = DepositOrder.Status.FAILED
        order.save(update_fields=["status"])
    return True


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

    if order.status == DepositOrder.Status.PENDING and order.method == "pluspesa":
        _sync_pluspesa_order(order)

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


# ─────────────────────────────────────────────────────────────────────────────
# 5. PlusPesa webhook (called by PlusPesa, no JWT auth)
# ─────────────────────────────────────────────────────────────────────────────

@csrf_exempt
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([])
def pluspesa_webhook(request):
    """
    PlusPesa POSTs { uuid, reference, external_id, status, amount, currency,
    provider } when a collection succeeds or fails. It must get HTTP 200 or it
    retries with backoff.

    The payload is never trusted on its own: if PLUSPESA_CALLBACK_SECRET is set
    the X-PlusPesa-Signature must match, and either way the result is
    re-checked against PlusPesa's status endpoint before anything is credited.
    """
    raw = request.body  # read before anything touches request.data

    if getattr(settings, "PLUSPESA_CALLBACK_SECRET", ""):
        signature = request.headers.get("X-PlusPesa-Signature", "")
        if not pluspesa_verify_signature(raw, signature):
            log.warning("[pluspesa_webhook] signature mismatch")
            return Response({"error": "Invalid signature."}, status=401)

    try:
        payload = json.loads(raw or b"{}")
    except Exception:
        return Response({"error": "Invalid JSON."}, status=400)

    external_id = str(payload.get("external_id") or "")
    order = DepositOrder.objects.filter(merchant_trade_no=external_id, method="pluspesa").first()
    if not order:
        # 200 on purpose: retrying an order we don't have can never succeed.
        log.warning(f"[pluspesa_webhook] unknown external_id={external_id!r}")
        return Response({"ok": False, "error": "Unknown order."})

    if order.credited:
        return Response({"ok": True})  # webhooks can repeat

    if not order.poll_url:
        # Webhook beat our own save of the reference — ask them to retry.
        return Response({"error": "Order not ready."}, status=503)

    # Applies success (credits even if we had already marked it expired, since
    # the money did arrive) or failure. Not rate-limited: this is the real event.
    if not _sync_pluspesa_order(order, throttle=False):
        # Couldn't confirm with PlusPesa. Non-200 makes PlusPesa retry, so a
        # paid customer is never left uncredited because of one failed lookup.
        return Response({"error": "Could not verify payment yet."}, status=502)

    return Response({"ok": True})