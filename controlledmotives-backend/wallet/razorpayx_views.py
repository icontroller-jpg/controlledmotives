"""
wallet/razorpayx_views.py
-------------------------
Cash-out (bank account / UPI) endpoints using RazorpayX Payouts — the
second withdrawal rail alongside payout_views.py's Stripe card flow.

RazorpayX has no "card payout" concept — it only pays out to a fund
account of type bank_account or vpa — so this file mirrors
payout_views.py's shape (setup/attach → list → delete → withdraw) with
those two destination types instead of a card.

Mount in wallet/urls.py — see bottom of this file for the urlpatterns snippet.

Required env vars (add to .env / Render dashboard):
    RAZORPAY_KEY_ID             rzp_live_...
    RAZORPAY_KEY_SECRET         ...
    RAZORPAYX_ACCOUNT_NUMBER    your RazorpayX current account number
    RAZORPAYX_WEBHOOK_SECRET    ...
    RAZORPAYX_MIN_PAYOUT_INR    100          (optional, defaults to 100)

Flow:
    1. POST   payout/bank-accounts/add/            → creates Razorpay
       Contact + Fund Account, saves PayoutBankAccount
    2. GET    payout/bank-accounts/                 → list saved accounts
    3. DELETE payout/bank-accounts/<id>/            → remove one
    4. POST   payout/razorpayx/withdraw/            → debit balance +
       trigger RazorpayX payout
    5. POST   payout/razorpayx/webhook/             → payout status updates
"""

import hmac
import hashlib
import time
from decimal import Decimal

import requests as pyrequests

from django.conf import settings
from django.core.cache import cache
from django.db import transaction as db_transaction
from django.views.decorators.csrf import csrf_exempt

from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response

from .models import AssetBalance, get_or_create_balance
from .models import PayoutBankAccount, RazorpayXPayout, WithdrawalOTP
from .throttles import WithdrawalThrottle

import logging
import traceback

log = logging.getLogger(__name__)

RAZORPAY_KEY_ID          = getattr(settings, "RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET      = getattr(settings, "RAZORPAY_KEY_SECRET", "")
RAZORPAYX_ACCOUNT_NUMBER = getattr(settings, "RAZORPAYX_ACCOUNT_NUMBER", "")
RAZORPAYX_WEBHOOK_SECRET = getattr(settings, "RAZORPAYX_WEBHOOK_SECRET", "")
RAZORPAYX_MIN_PAYOUT_INR = Decimal(str(getattr(settings, "RAZORPAYX_MIN_PAYOUT_INR", "100")))
MIN_PAYOUT_USD           = Decimal("5.00")  # matches payout_views.py's card minimum

_FX_CACHE_KEY = "razorpayx:fx:usd_inr"
_FX_CACHE_TTL = 6 * 60 * 60  # 6h


# ─────────────────────────────────────────────────────────────────────────────
# Internal helpers
# ─────────────────────────────────────────────────────────────────────────────

def _razorpay_auth():
    return (RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET)


def _usd_to_inr(usd_amount: Decimal) -> Decimal:
    """
    Converts USD to INR using Frankfurter's spot rate, cached for 6h.
    Raises RuntimeError rather than silently falling back to a stale/zero
    rate — under-quoting a payout amount is worse than failing it outright.
    """
    rate = cache.get(_FX_CACHE_KEY)
    if rate is None:
        try:
            resp = pyrequests.get(
                "https://api.frankfurter.dev/v1/latest",
                params={"base": "USD", "symbols": "INR"},
                timeout=8,
            )
            resp.raise_for_status()
            rate = resp.json().get("rates", {}).get("INR")
        except pyrequests.exceptions.RequestException as e:
            raise RuntimeError(f"Could not reach the USD/INR rate feed: {e}")
        if not rate:
            raise RuntimeError("USD/INR rate unavailable from rate feed.")
        cache.set(_FX_CACHE_KEY, rate, _FX_CACHE_TTL)
    return (usd_amount * Decimal(str(rate))).quantize(Decimal("0.01"))


def _serialize_bank_account(acc: PayoutBankAccount) -> dict:
    return {
        "id":                   acc.id,
        "account_type":         acc.account_type,
        "account_holder_name":  acc.account_holder_name,
        "account_number_last4": acc.account_number_last4,
        "ifsc":                 acc.ifsc,
        "vpa":                  acc.vpa,
        "is_default":           acc.is_default,
    }


def _refund_balance(user, amount_usd: Decimal):
    """Credit USD balance back if a payout fails after debit."""
    try:
        get_or_create_balance(user, "USD").credit(amount_usd)
    except Exception:
        import logging
        logging.getLogger(__name__).error(
            f"REFUND FAILED for user {user.id} amount {amount_usd} USD (razorpayx)"
        )


# ─────────────────────────────────────────────────────────────────────────────
# 1. Add bank account / UPI ID
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def payout_bank_account_add(request):
    """
    Body (bank):
        account_type: "bank", account_holder_name, account_number, ifsc
    Body (upi):
        account_type: "upi", vpa

    Creates a Razorpay Contact + Fund Account for the user, then stores a
    local record pointing at it. Response: serialised PayoutBankAccount.
    """
    try:
        return _payout_bank_account_add(request)
    except Exception as e:
        tb = traceback.format_exc()
        log.error(f"[payout_bank_account_add] unhandled exception for user={request.user.id}: {e}\n{tb}")
        error_body = {"error": "Something went wrong adding this account.", "error_type": "UNEXPECTED_ERROR"}
        if settings.DEBUG:
            error_body["exception"] = str(e)
            error_body["traceback"] = tb
        return Response(error_body, status=500)


def _payout_bank_account_add(request):
    account_type = request.data.get("account_type")
    if account_type not in (PayoutBankAccount.AccountType.BANK, PayoutBankAccount.AccountType.UPI):
        return Response({"error": "account_type must be 'bank' or 'upi'."}, status=400)

    # ── Explicit config check — this is almost certainly what's crashing.
    # Without this check, a missing key means _razorpay_auth() returns
    # (None, None), requests silently sends unauthenticated, Razorpay
    # returns a 401 as HTML/plain-text (not JSON), and .json() on that
    # response throws deep inside the try block below — that's a plausible
    # source of an unhandled exception that never reaches your except. ──
    missing = [name for name, val in (
        ("RAZORPAY_KEY_ID", RAZORPAY_KEY_ID),
        ("RAZORPAY_KEY_SECRET", RAZORPAY_KEY_SECRET),
    ) if not val]
    if missing:
        log.error(f"[payout_bank_account_add] missing env vars: {missing}")
        return Response({
            "error": "Razorpay is not configured on the server.",
            "error_type": "RAZORPAY_NOT_CONFIGURED",
            "missing": missing if settings.DEBUG else None,
        }, status=500)

    user = request.user

    try:
        contact_resp = pyrequests.post(
            "https://api.razorpay.com/v1/contacts",
            auth=_razorpay_auth(),
            json={
                "name":         user.get_full_name() or user.username,
                "email":        user.email,
                "type":         "customer",
                "reference_id": str(user.id),
            },
            timeout=10,
        )
        contact_resp.raise_for_status()
        contact = contact_resp.json()
    except pyrequests.exceptions.HTTPError as e:
        body = e.response.text if e.response is not None else str(e)
        log.error(f"[payout_bank_account_add] Razorpay contact creation HTTP error: {body}")
        return Response({"error": f"Razorpay rejected the contact request: {body}"}, status=400)
    except pyrequests.exceptions.RequestException as e:
        log.error(f"[payout_bank_account_add] Razorpay contact creation network error: {e}")
        return Response({"error": f"Could not create Razorpay contact: {e}"}, status=502)
    except ValueError as e:
        # contact_resp.json() failed to parse — response wasn't JSON at all
        raw = contact_resp.text if 'contact_resp' in dir() else "<no response>"
        log.error(f"[payout_bank_account_add] Razorpay contact response not JSON: {raw}")
        return Response({"error": "Razorpay returned an unexpected response.", "error_type": "RAZORPAY_BAD_RESPONSE"}, status=502)

    fa_payload = {"contact_id": contact["id"]}
    account_holder_name = ""
    account_number = ""
    ifsc = ""
    vpa = ""

    if account_type == PayoutBankAccount.AccountType.BANK:
        account_holder_name = (request.data.get("account_holder_name") or "").strip()
        account_number      = (request.data.get("account_number") or "").strip()
        ifsc                = (request.data.get("ifsc") or "").strip().upper()
        if not (account_holder_name and account_number and ifsc):
            return Response({"error": "account_holder_name, account_number, and ifsc are required."}, status=400)
        fa_payload["account_type"] = "bank_account"
        fa_payload["bank_account"] = {
            "name":           account_holder_name,
            "ifsc":           ifsc,
            "account_number": account_number,
        }
    else:
        vpa = (request.data.get("vpa") or "").strip()
        if not vpa or "@" not in vpa:
            return Response({"error": "A valid UPI ID (e.g. name@bank) is required."}, status=400)
        fa_payload["account_type"] = "vpa"
        fa_payload["vpa"] = {"address": vpa}

    try:
        fa_resp = pyrequests.post(
            "https://api.razorpay.com/v1/fund_accounts",
            auth=_razorpay_auth(),
            json=fa_payload,
            timeout=10,
        )
        fa_resp.raise_for_status()
        fund_account = fa_resp.json()
    except pyrequests.exceptions.HTTPError as e:
        try:
            description = e.response.json().get("error", {}).get("description", str(e))
        except Exception:
            description = e.response.text if e.response is not None else str(e)
        log.error(f"[payout_bank_account_add] Razorpay fund_account HTTP error: {description}")
        return Response({"error": f"Razorpay: {description}"}, status=400)
    except pyrequests.exceptions.RequestException as e:
        log.error(f"[payout_bank_account_add] Razorpay fund_account network error: {e}")
        return Response({"error": f"Could not create fund account: {e}"}, status=502)

    is_first = not PayoutBankAccount.objects.filter(user=user).exists()

    record = PayoutBankAccount.objects.create(
        user=user,
        account_type=account_type,
        account_holder_name=account_holder_name,
        account_number_last4=account_number[-4:] if account_number else "",
        ifsc=ifsc,
        vpa=vpa,
        razorpay_contact_id=contact["id"],
        razorpay_fund_account_id=fund_account["id"],
        is_default=is_first,
    )
    return Response(_serialize_bank_account(record), status=201)

# ─────────────────────────────────────────────────────────────────────────────
# 2. List bank accounts / UPI IDs
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def payout_bank_accounts_list(request):
    accounts = PayoutBankAccount.objects.filter(user=request.user)
    return Response([_serialize_bank_account(a) for a in accounts])


# ─────────────────────────────────────────────────────────────────────────────
# 3. Delete bank account / UPI ID
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def payout_bank_account_delete(request, account_id):
    try:
        account = PayoutBankAccount.objects.get(id=account_id, user=request.user)
    except PayoutBankAccount.DoesNotExist:
        return Response({"error": "Account not found."}, status=404)

    if RazorpayXPayout.objects.filter(
        bank_account=account,
        status__in=[RazorpayXPayout.Status.PENDING, RazorpayXPayout.Status.PROCESSING],
    ).exists():
        return Response({"error": "Cannot remove an account with a payout in progress."}, status=400)

    was_default = account.is_default
    account.delete()

    if was_default:
        next_account = PayoutBankAccount.objects.filter(user=request.user).first()
        if next_account:
            next_account.is_default = True
            next_account.save(update_fields=["is_default"])

    return Response({"success": True})


# ─────────────────────────────────────────────────────────────────────────────
# 4. Withdraw (the main bank/UPI cash-out endpoint)
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([WithdrawalThrottle])
def razorpayx_withdraw(request):
    """
    Body:
        bank_account_id  int   — PayoutBankAccount.id
        amount_usd       str   — amount user wants to receive (before fee)
        mode              str   — "IMPS" | "NEFT" | "UPI" (UPI is forced
                                   automatically if the account is a UPI id)
        otp               str   — withdrawal verification code

    Note: unlike payout_withdraw, this rail only accepts USD balance —
    RazorpayX settles in INR, and stacking an ETH→INR conversion on top of
    the existing USD→INR one just compounds price-feed risk for no benefit.
    If you want ETH-source withdrawals here too, copy payout_withdraw's
    ETH-conversion block before the debit below.
    """
    if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET:
        return Response({"error": "Razorpay is not configured on the server."}, status=500)
    if not RAZORPAYX_ACCOUNT_NUMBER:
        return Response({"error": "RAZORPAYX_ACCOUNT_NUMBER is not configured on the server."}, status=500)

    bank_account_id = request.data.get("bank_account_id")
    amount_raw      = request.data.get("amount_usd", "")
    mode            = (request.data.get("mode") or "IMPS").upper()

    # ── Validate bank account ──
    try:
        bank_account = PayoutBankAccount.objects.get(id=bank_account_id, user=request.user)
    except PayoutBankAccount.DoesNotExist:
        return Response({"error": "Bank account or UPI ID not found."}, status=404)

    # ── Validate OTP — identical check to payout_withdraw ──
    otp_code = request.data.get("otp", "").strip()
    if not otp_code:
        return Response({"error": "Verification code is required."}, status=400)

    otp = (
        WithdrawalOTP.objects
        .filter(user=request.user, code=otp_code, used=False)
        .order_by("-created_at")
        .first()
    )
    if not otp or not otp.is_valid():
        return Response({"error": "Invalid or expired code. Please request a new one."}, status=400)

    otp.used = True
    otp.save(update_fields=["used"])

    # ── Validate mode ──
    if mode not in (RazorpayXPayout.Mode.IMPS, RazorpayXPayout.Mode.NEFT, RazorpayXPayout.Mode.UPI):
        return Response({"error": "mode must be 'IMPS', 'NEFT', or 'UPI'."}, status=400)

    if bank_account.account_type == PayoutBankAccount.AccountType.UPI:
        mode = RazorpayXPayout.Mode.UPI
    elif mode == RazorpayXPayout.Mode.UPI:
        return Response({"error": "UPI mode requires a UPI-linked account."}, status=400)

    # ── Validate amount ──
    try:
        amount_usd = Decimal(str(amount_raw))
        if amount_usd < MIN_PAYOUT_USD:
            raise ValueError
    except (ValueError, Exception):
        return Response({"error": f"Minimum withdrawal is ${MIN_PAYOUT_USD}."}, status=400)

    try:
        amount_inr = _usd_to_inr(amount_usd)
    except RuntimeError as e:
        return Response({"error": str(e)}, status=502)

    if amount_inr < RAZORPAYX_MIN_PAYOUT_INR:
        return Response({"error": "Converted amount is below the minimum payout amount."}, status=400)

    amount_paise = int((amount_inr * 100).to_integral_value())
    idempotency_key = f"payout_{request.user.id}_{int(time.time() * 1000)}"

    # ── Debit internal USD balance ──
    try:
        with db_transaction.atomic():
            balance = get_or_create_balance(request.user, "USD")
            balance.debit(amount_usd)  # raises ValueError if insufficient
    except ValueError as e:
        return Response({"error": str(e)}, status=400)

    payout_record = RazorpayXPayout.objects.create(
        user=request.user,
        bank_account=bank_account,
        amount_usd=amount_usd,
        amount_inr=amount_inr,
        mode=mode,
        idempotency_key=idempotency_key,
        status=RazorpayXPayout.Status.PENDING,
    )

    # ── Trigger RazorpayX payout ──
    payload = {
        "account_number": RAZORPAYX_ACCOUNT_NUMBER,
        "fund_account_id": bank_account.razorpay_fund_account_id,
        "amount": amount_paise,
        "currency": "INR",
        "mode": mode,
        "purpose": "payout",
        "queue_if_low_balance": True,
        "reference_id": str(payout_record.id),
        "narration": "Controlled Motives payout",
    }

    try:
        log.info(
            "[RazorpayX] Creating payout "
            "user=%s payout_id=%s amount_paise=%s mode=%s fund_account=%s",
            request.user.id,
            payout_record.id,
            amount_paise,
            mode,
            bank_account.razorpay_fund_account_id,
        )

        resp = pyrequests.post(
            "https://api.razorpay.com/v1/payouts",
            auth=_razorpay_auth(),
            headers={
                "Content-Type": "application/json",
                "X-Payout-Idempotency": idempotency_key,
            },
            json=payload,
            timeout=15,
        )

        # Always capture Razorpay's actual response
        log.info(
            "[RazorpayX] HTTP status=%s",
            resp.status_code,
        )

        if not resp.ok:
            # Do NOT hide Razorpay's error body
            try:
                razorpay_error = resp.json()
            except ValueError:
                razorpay_error = {
                    "raw_response": resp.text
                }

            log.error(
                "[RazorpayX] Payout rejected: %s",
                razorpay_error,
            )

            # Refund the internal USD balance
            _refund_balance(request.user, amount_usd)

            payout_record.status = RazorpayXPayout.Status.FAILED

            # Store useful error information instead of only
            # "400 Client Error"
            payout_record.failure_reason = str(razorpay_error)[:1000]

            payout_record.save(
                update_fields=[
                    "status",
                    "failure_reason",
                    "updated_at",
                ]
            )

            # Return Razorpay's actual error to the frontend
            return Response(
                {
                    "success": False,
                    "error": "Razorpay rejected the payout.",
                    "razorpay_status": resp.status_code,
                    "razorpay_error": razorpay_error,
                    "payout_id": payout_record.id,
                    "amount_usd": str(amount_usd),
                    "amount_inr": str(amount_inr),
                    "mode": mode,
                },
                status=502,
            )

        # Successful Razorpay response
        try:
            rp_payout = resp.json()
        except ValueError:
            log.error(
                "[RazorpayX] Successful response was not valid JSON: %s",
                resp.text,
            )

            _refund_balance(request.user, amount_usd)

            payout_record.status = RazorpayXPayout.Status.FAILED
            payout_record.failure_reason = (
                "Razorpay returned a non-JSON successful response."
            )
            payout_record.save(
                update_fields=[
                    "status",
                    "failure_reason",
                    "updated_at",
                ]
            )

            return Response(
                {
                    "success": False,
                    "error": "Razorpay returned an unexpected response.",
                    "razorpay_status": resp.status_code,
                },
                status=502,
            )

    except pyrequests.exceptions.Timeout:
        log.error("[RazorpayX] Request timed out.")

        _refund_balance(request.user, amount_usd)

        payout_record.status = RazorpayXPayout.Status.FAILED
        payout_record.failure_reason = "Razorpay request timed out."
        payout_record.save(
            update_fields=[
                "status",
                "failure_reason",
                "updated_at",
            ]
        )

        return Response(
            {
                "success": False,
                "error": "Razorpay request timed out. Your balance has been restored.",
                "payout_id": payout_record.id,
            },
            status=504,
        )

    except pyrequests.exceptions.RequestException as e:
        log.exception(
            "[RazorpayX] Network/request error while creating payout."
        )

        _refund_balance(request.user, amount_usd)

        payout_record.status = RazorpayXPayout.Status.FAILED
        payout_record.failure_reason = str(e)[:1000]
        payout_record.save(
            update_fields=[
                "status",
                "failure_reason",
                "updated_at",
            ]
        )

        return Response(
            {
                "success": False,
                "error": "Could not connect to Razorpay.",
                "details": str(e),
                "payout_id": payout_record.id,
            },
            status=502,
        )

    # ── Razorpay accepted the payout ──

    payout_record.razorpayx_payout_id = rp_payout.get("id", "")

    payout_record.status = {
        "processing": RazorpayXPayout.Status.PROCESSING,
        "queued": RazorpayXPayout.Status.PENDING,
        "processed": RazorpayXPayout.Status.PROCESSED,
    }.get(
        rp_payout.get("status"),
        RazorpayXPayout.Status.PROCESSING,
    )

    payout_record.save(
        update_fields=[
            "razorpayx_payout_id",
            "status",
            "updated_at",
        ]
    )

    eta = (
        "within minutes"
        if mode in (
            RazorpayXPayout.Mode.IMPS,
            RazorpayXPayout.Mode.UPI,
        )
        else "same day, batched"
    )

    return Response(
        {
            "success": True,
            "payout_id": payout_record.id,
            "razorpayx_payout_id": payout_record.razorpayx_payout_id,
            "status": payout_record.status,
            "amount_usd": str(amount_usd),
            "amount_inr": str(amount_inr),
            "fee_usd": "0.00",
            "net_usd": str(amount_usd),
            "method": (
                "instant"
                if mode in (
                    RazorpayXPayout.Mode.IMPS,
                    RazorpayXPayout.Mode.UPI,
                )
                else "standard"
            ),
            "mode": mode,
            "eta": eta,
        }
    )


# ─────────────────────────────────────────────────────────────────────────────
# 5. Webhook — payout status updates
# ─────────────────────────────────────────────────────────────────────────────

@csrf_exempt
@api_view(["POST"])
@permission_classes([AllowAny])
def razorpayx_webhook(request):
    """
    RazorpayX POSTs here on payout.processed / payout.failed /
    payout.reversed. Failed/reversed payouts get their USD refunded back
    to the user's AssetBalance — guarded by reversed_to_wallet so a
    duplicate webhook delivery can't double-credit.
    """
    signature = request.META.get("HTTP_X_RAZORPAY_SIGNATURE")
    if not signature or not RAZORPAYX_WEBHOOK_SECRET:
        return Response({"error": "Webhook not configured or signature missing."}, status=400)

    expected = hmac.new(RAZORPAYX_WEBHOOK_SECRET.encode(), msg=request.body, digestmod=hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return Response({"error": "Invalid webhook signature."}, status=400)

    event      = request.data
    event_type = event.get("event")
    entity     = event.get("payload", {}).get("payout", {}).get("entity", {})

    payout = RazorpayXPayout.objects.filter(id=entity.get("reference_id")).first()
    if not payout:
        payout = RazorpayXPayout.objects.filter(razorpayx_payout_id=entity.get("id")).first()
    if not payout:
        return Response({"ok": True, "ignored": True})

    if event_type == "payout.processed":
        payout.status = RazorpayXPayout.Status.PROCESSED
        payout.save(update_fields=["status", "updated_at"])

    elif event_type in ("payout.failed", "payout.reversed"):
        payout.status = RazorpayXPayout.Status.FAILED if event_type == "payout.failed" else RazorpayXPayout.Status.REVERSED
        if not payout.reversed_to_wallet and payout.user_id:
            with db_transaction.atomic():
                get_or_create_balance(payout.user, "USD").credit(payout.amount_usd)
                payout.reversed_to_wallet = True
        payout.save(update_fields=["status", "reversed_to_wallet", "updated_at"])

    return Response({"ok": True})


# ─────────────────────────────────────────────────────────────────────────────
# urls.py snippet — add alongside the existing payout_views.py imports:
#
# from .razorpayx_views import (
#     payout_bank_accounts_list,
#     payout_bank_account_add,
#     payout_bank_account_delete,
#     razorpayx_withdraw,
#     razorpayx_webhook,
# )
#
# path("payout/bank-accounts/",                  payout_bank_accounts_list,  name="payout-bank-accounts"),
# path("payout/bank-accounts/add/",              payout_bank_account_add,   name="payout-bank-account-add"),
# path("payout/bank-accounts/<int:account_id>/", payout_bank_account_delete, name="payout-bank-account-delete"),
# path("payout/razorpayx/withdraw/",             razorpayx_withdraw,        name="razorpayx-withdraw"),
# path("payout/razorpayx/webhook/",              razorpayx_webhook,         name="razorpayx-webhook"),
# ─────────────────────────────────────────────────────────────────────────────