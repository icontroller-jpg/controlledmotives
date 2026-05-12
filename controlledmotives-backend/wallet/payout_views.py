"""
wallet/payout_views.py
----------------------
Cash-out (bank card) endpoints using Stripe Connect + Instant/Standard Payouts.

Mount in wallet/urls.py — see bottom of this file for the urlpatterns snippet.

Required env vars (add to .env / Render dashboard):
    STRIPE_SECRET_KEY           sk_live_...
    STRIPE_PUBLISHABLE_KEY      pk_live_...
    INSTANT_PAYOUT_FEE_PERCENT  1.5        (optional, defaults to 1.5)

Flow:
    1. POST  payout/setup-intent/   → client_secret + publishable_key
    2. Frontend: stripe.js collects card → confirmCardSetup → payment_method_id
    3. POST  payout/attach-card/    → saves PayoutCard
    4. GET   payout/cards/          → list saved cards
    5. DELETE payout/cards/<id>/   → remove card
    6. POST  payout/withdraw/       → debit balance + trigger Stripe payout
"""

import stripe
from decimal import Decimal, ROUND_DOWN

from django.conf import settings
from django.db import transaction as db_transaction

from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import AssetBalance, get_or_create_balance
from .models import StripeConnectAccount, PayoutCard, PayoutTransaction
from .throttles import WithdrawalThrottle

stripe.api_key = settings.STRIPE_SECRET_KEY

INSTANT_FEE_PCT = Decimal(
    str(getattr(settings, "INSTANT_PAYOUT_FEE_PERCENT", "1.5"))
)
MIN_PAYOUT_USD  = Decimal("5.00")   # Stripe minimum is ~$1; we enforce $5


# ─────────────────────────────────────────────────────────────────────────────
# Internal helpers
# ─────────────────────────────────────────────────────────────────────────────

def _get_or_create_connect_account(user) -> "StripeConnectAccount":
    """
    Lazily create a Stripe Custom connected account for this user.
    Custom = platform controls the UI; Stripe handles money movement.
    """
    try:
        return StripeConnectAccount.objects.get(user=user)
    except StripeConnectAccount.DoesNotExist:
        pass

    acct = stripe.Account.create(
        type="custom",
        country="IN",
        email=user.email,
        capabilities={"transfers": {"requested": True}},
        # Accept recipient service agreement on user's behalf (platform ToS)
        tos_acceptance={"service_agreement": "recipient"},
        metadata={"user_id": str(user.id), "username": user.username},
    )

    return StripeConnectAccount.objects.create(
        user=user,
        stripe_account_id=acct.id,
    )


def _cents(usd: Decimal) -> int:
    return int((usd * 100).to_integral_value())


def _usd_from_eth(eth_amount: Decimal, eth_price_usd: Decimal) -> Decimal:
    return (eth_amount * eth_price_usd).quantize(Decimal("0.01"), rounding=ROUND_DOWN)


# ─────────────────────────────────────────────────────────────────────────────
# 1. Setup Intent
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def payout_setup_intent(request):
    """
    Creates a Stripe SetupIntent so the frontend can collect a debit card
    via Stripe.js without raw card numbers touching your server.

    Response:
        client_secret       — passed to stripe.confirmCardSetup()
        publishable_key     — used to initialise loadStripe()
        stripe_account_id   — the connected account ID (needed for Stripe.js)
    """
    connect = _get_or_create_connect_account(request.user)

    intent = stripe.SetupIntent.create(
        usage="off_session",
        stripe_account=connect.stripe_account_id,
        metadata={"user_id": str(request.user.id)},
    )

    return Response({
        "client_secret":     intent.client_secret,
        "publishable_key":   settings.STRIPE_PUBLISHABLE_KEY,
        "stripe_account_id": connect.stripe_account_id,
    })


# ─────────────────────────────────────────────────────────────────────────────
# 2. Attach card
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def payout_attach_card(request):
    """
    Body: { payment_method_id: "pm_..." }

    After Stripe.js calls confirmCardSetup successfully, the frontend gets
    a payment_method_id.  This endpoint:
        1. Creates an external account token from the PM
        2. Attaches it to the user's Connect account
        3. Saves a PayoutCard record (display data only)

    Response: serialised PayoutCard
    """
    pm_id = (request.data.get("payment_method_id") or "").strip()
    if not pm_id:
        return Response({"error": "payment_method_id is required."}, status=400)

    connect = _get_or_create_connect_account(request.user)

    try:
        # Retrieve PM to confirm it belongs to this connected account
        pm = stripe.PaymentMethod.retrieve(
            pm_id,
            stripe_account=connect.stripe_account_id,
        )

        # Convert to an external-account token (required for Connect payouts)
        token = stripe.Token.create(
            card={"payment_method": pm_id},
            stripe_account=connect.stripe_account_id,
        )

        ext_acct = stripe.Account.create_external_account(
            connect.stripe_account_id,
            external_account=token.id,
        )

    except stripe.error.StripeError as e:
        return Response({"error": e.user_message or str(e)}, status=400)

    # Instant payout eligibility is on the external account object
    instant_methods = getattr(ext_acct, "available_payout_methods", []) or []
    supports_instant = "instant" in instant_methods

    is_first = not PayoutCard.objects.filter(user=request.user).exists()

    card_obj = getattr(ext_acct, "card", ext_acct)

    payout_card = PayoutCard.objects.create(
        user=request.user,
        stripe_external_account_id=ext_acct.id,
        brand=getattr(card_obj, "brand", "").lower(),
        last4=getattr(card_obj, "last4", ""),
        exp_month=getattr(card_obj, "exp_month", None),
        exp_year=getattr(card_obj, "exp_year", None),
        is_default=is_first,
        supports_instant=supports_instant,
    )

    return Response(_serialize_card(payout_card), status=201)


# ─────────────────────────────────────────────────────────────────────────────
# 3. List cards
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def payout_cards_list(request):
    cards = PayoutCard.objects.filter(user=request.user)
    return Response([_serialize_card(c) for c in cards])


# ─────────────────────────────────────────────────────────────────────────────
# 4. Delete card
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def payout_card_delete(request, card_id):
    try:
        card = PayoutCard.objects.get(id=card_id, user=request.user)
    except PayoutCard.DoesNotExist:
        return Response({"error": "Card not found."}, status=404)

    # Remove from Stripe too
    try:
        connect = StripeConnectAccount.objects.get(user=request.user)
        stripe.Account.delete_external_account(
            connect.stripe_account_id,
            card.stripe_external_account_id,
        )
    except (StripeConnectAccount.DoesNotExist, stripe.error.StripeError):
        pass  # Still delete locally even if Stripe call fails

    # If this was the default, promote the next card
    was_default = card.is_default
    card.delete()

    if was_default:
        next_card = PayoutCard.objects.filter(user=request.user).first()
        if next_card:
            next_card.is_default = True
            next_card.save(update_fields=["is_default"])

    return Response({"success": True})


# ─────────────────────────────────────────────────────────────────────────────
# 5. Withdraw (the main cash-out endpoint)
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([WithdrawalThrottle])
def payout_withdraw(request):
    """
    Body:
        card_id       int    — PayoutCard.id
        amount_usd    str    — amount user wants to receive (before fee)
        method        str    — "instant" | "standard"
        source_asset  str    — "USD" | "ETH"

    Flow:
        1. Validate inputs
        2. Debit internal balance (USD or ETH→USD convert)
        3. Create Stripe payout to the connected account's external card
        4. Save PayoutTransaction audit record
        5. Return result

    Note: For ETH source, we convert at the current stored eth_price_usd
    from the wallet_info endpoint. The user already saw this rate in the UI.
    """
    card_id      = request.data.get("card_id")
    amount_raw   = request.data.get("amount_usd", "")
    method       = request.data.get("method", "standard").lower()
    source_asset = request.data.get("source_asset", "USD").upper()

    # ── Validate card ──
    try:
        payout_card = PayoutCard.objects.get(id=card_id, user=request.user)
    except PayoutCard.DoesNotExist:
        return Response({"error": "Card not found."}, status=404)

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

    # ── Validate method ──
    if method not in ("instant", "standard"):
        return Response({"error": "method must be 'instant' or 'standard'."}, status=400)

    if method == "instant" and not payout_card.supports_instant:
        return Response({"error": "This card does not support instant payouts."}, status=400)

    # ── Validate amount ──
    try:
        amount_usd = Decimal(str(amount_raw))
        if amount_usd < MIN_PAYOUT_USD:
            raise ValueError
    except (ValueError, Exception):
        return Response({"error": f"Minimum withdrawal is ${MIN_PAYOUT_USD}."}, status=400)

    # ── Fee calculation ──
    fee_usd = Decimal("0.00")
    if method == "instant":
        fee_usd = (amount_usd * INSTANT_FEE_PCT / 100).quantize(Decimal("0.01"))

    net_usd = amount_usd - fee_usd   # what user receives

    # ── Debit internal balance ──
    try:
        with db_transaction.atomic():
            if source_asset == "ETH":
                from .models import WalletBalance
                from wallet.views import _get_w3
                # Get current ETH price
                try:
                    from .binance import get_market_price
                    eth_price = Decimal(str(get_market_price("ETHUSDT")))
                except Exception:
                    return Response({"error": "Could not fetch ETH price. Try again."}, status=502)

                eth_needed = (amount_usd / eth_price).quantize(Decimal("0.000001"), rounding=ROUND_DOWN)
                eth_balance = get_or_create_balance(request.user, "ETH")
                eth_balance.debit(eth_needed)   # raises ValueError if insufficient
            else:
                usd_balance = get_or_create_balance(request.user, "USD")
                usd_balance.debit(amount_usd)   # raises ValueError if insufficient
    except ValueError as e:
        return Response({"error": str(e)}, status=400)

    # ── Trigger Stripe payout ──
    try:
        connect = StripeConnectAccount.objects.get(user=request.user)
    except StripeConnectAccount.DoesNotExist:
        # Refund the balance debit and bail
        _refund_balance(request.user, source_asset, amount_usd)
        return Response({"error": "Stripe account not found. Please add a card first."}, status=400)

    payout_record = PayoutTransaction.objects.create(
        user=request.user,
        payout_card=payout_card,
        source_asset=source_asset,
        amount_usd=amount_usd,
        fee_usd=fee_usd,
        net_usd=net_usd,
        method=method,
        status=PayoutTransaction.Status.PENDING,
    )

    try:
        stripe_payout = stripe.Payout.create(
            amount=_cents(net_usd),
            currency="usd",
            method=method,                                      # "instant" or "standard"
            destination=payout_card.stripe_external_account_id,
            metadata={
                "user_id":            str(request.user.id),
                "payout_record_id":   str(payout_record.id),
                "source_asset":       source_asset,
            },
            stripe_account=connect.stripe_account_id,
        )

        payout_record.stripe_payout_id = stripe_payout.id
        payout_record.status = PayoutTransaction.Status.PAID
        payout_record.save(update_fields=["stripe_payout_id", "status", "updated_at"])

    except stripe.error.StripeError as e:
        # Refund the internal balance debit
        _refund_balance(request.user, source_asset, amount_usd)
        payout_record.status = PayoutTransaction.Status.FAILED
        payout_record.failure_message = e.user_message or str(e)
        payout_record.save(update_fields=["status", "failure_message", "updated_at"])
        return Response({"error": e.user_message or "Payout failed. Please try again."}, status=400)

    eta = "within minutes" if method == "instant" else "1–2 business days"

    return Response({
        "success":          True,
        "payout_id":        payout_record.id,
        "stripe_payout_id": payout_record.stripe_payout_id,
        "amount_usd":       str(amount_usd),
        "fee_usd":          str(fee_usd),
        "net_usd":          str(net_usd),
        "method":           method,
        "card_last4":       payout_card.last4,
        "eta":              eta,
    })


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _serialize_card(c: PayoutCard) -> dict:
    return {
        "id":               c.id,
        "brand":            c.brand,
        "last4":            c.last4,
        "exp_month":        c.exp_month,
        "exp_year":         c.exp_year,
        "is_default":       c.is_default,
        "supports_instant": c.supports_instant,
    }


def _refund_balance(user, source_asset: str, amount_usd: Decimal):
    """Credit the balance back if the Stripe payout fails after debit."""
    try:
        if source_asset == "ETH":
            from .binance import get_market_price
            eth_price = Decimal(str(get_market_price("ETHUSDT")))
            eth_amount = (amount_usd / eth_price).quantize(Decimal("0.000001"), rounding=ROUND_DOWN)
            get_or_create_balance(user, "ETH").credit(eth_amount)
        else:
            get_or_create_balance(user, "USD").credit(amount_usd)
    except Exception:
        # Log this — manual reconciliation needed
        import logging
        logging.getLogger(__name__).error(
            f"REFUND FAILED for user {user.id} amount {amount_usd} {source_asset}"
        )


