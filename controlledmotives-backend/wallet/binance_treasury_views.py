"""
wallet/binance_treasury_views.py
---------------------------------
Staff-only treasury bridge: Paynow (ZW) settlement -> manual P2P buy
(fiat -> USDT, rate chosen by staff on Binance's own P2P UI, no
Convert/Spot API call) -> Binance Withdraw (USDT on-chain to the Indian
exchange / liquidity partner) -> partner confirms INR credited ->
unlocks RazorpayX payouts against that confirmed amount.

Every endpoint here is staff-initiated. The buy leg is manual-entry only
(Binance Convert was unreliable per-pair — error 345125 — and doesn't
apply to money that was never a Binance balance to begin with; P2P is
executed by hand, this just records it). The withdraw leg is still a
real Binance API call.

Mount in wallet/urls.py — see snippet at the bottom of this file.
"""

import logging
from decimal import Decimal

import requests as pyrequests
from django.db import transaction as db_transaction

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response

from . import binance
from .models import (
    BinanceTreasuryConversion,
    PlatformTreasury,
)

log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────

def _serialize_conversion(c: BinanceTreasuryConversion) -> dict:
    return {
        "id":                    c.id,
        "direction":             c.direction,
        "source_amount":         str(c.source_amount),
        "source_currency":       c.source_currency,
        "settled_amount":        str(c.settled_amount) if c.settled_amount is not None else None,
        "settled_currency":      c.settled_currency,
        "p2p_trader_note":       c.p2p_trader_note,
        "p2p_rate":              str(c.p2p_rate) if c.p2p_rate is not None else None,
        "network":               c.network,
        "destination_address":   c.destination_address,
        "tx_hash":               c.tx_hash,
        "binance_withdraw_id":   c.binance_withdraw_id,
        "amount_inr_confirmed":  str(c.amount_inr_confirmed) if c.amount_inr_confirmed is not None else None,
        "amount_inr_allocated":  str(c.amount_inr_allocated),
        "amount_inr_available":  str(_inr_available(c)),
        "status":                c.status,
        "failure_reason":        c.failure_reason,
        "notes":                 c.notes,
        "created_at":            c.created_at.isoformat(),
        "updated_at":            c.updated_at.isoformat(),
    }


def _inr_available(c: BinanceTreasuryConversion) -> Decimal:
    if c.amount_inr_confirmed is None:
        return Decimal("0.00")
    return c.amount_inr_confirmed - c.amount_inr_allocated


def _refund_treasury_usdt(amount: Decimal):
    try:
        with db_transaction.atomic():
            treasury = PlatformTreasury.objects.select_for_update().get_or_create(asset="USDT")[0]
            treasury.balance += amount
            treasury.save(update_fields=["balance", "updated_at"])
    except Exception:
        log.error(f"TREASURY REFUND FAILED for {amount} USDT — reconcile manually.")


# ─────────────────────────────────────────────────────────────────────────
# 1. Dashboard — treasury balances + recent conversions + live Binance
#    account snapshot + total INR available for RazorpayX payouts
# ─────────────────────────────────────────────────────────────────────────

@api_view(["GET"])
@permission_classes([IsAdminUser])
def treasury_dashboard(request):
    treasury_rows = PlatformTreasury.objects.all()
    recent = BinanceTreasuryConversion.objects.all()[:50]

    try:
        live_balances = binance.get_account_balances()
    except Exception as e:
        log.error(f"[treasury_dashboard] could not fetch Binance balances: {e}")
        live_balances = None

    inr_available = sum(
        (_inr_available(c) for c in BinanceTreasuryConversion.objects.filter(
            direction=BinanceTreasuryConversion.Direction.WITHDRAW,
            amount_inr_confirmed__isnull=False,
        )),
        Decimal("0.00"),
    )

    return Response({
        "platform_treasury": [
            {"asset": t.asset, "balance": str(t.balance)} for t in treasury_rows
        ],
        "binance_live_balances": live_balances,
        "inr_available_for_payouts": str(inr_available),
        "recent_conversions": [_serialize_conversion(c) for c in recent],
    })


# ─────────────────────────────────────────────────────────────────────────
# 2. Buy leg — record a manual P2P purchase (staff already executed the
#    trade by hand on Binance P2P; this logs the rate and credits treasury)
# ─────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAdminUser])
def binance_record_p2p_buy(request):
    """
    Body: { source_amount: "500.00", source_currency: "USD",
            p2p_trader_note: "...", p2p_rate: "...",  (fiat per 1 USDT)
            notes: "..." (optional) }
    amount_usdt is derived as source_amount / p2p_rate. Credits
    PlatformTreasury('USDT') immediately — this is a completed trade
    being logged, not a pending one.
    """
    trader_note = (request.data.get("p2p_trader_note") or "").strip()
    source_currency = (request.data.get("source_currency") or "USD").strip().upper()
    if not trader_note:
        return Response({"error": "p2p_trader_note is required."}, status=400)

    try:
        source_amount = Decimal(str(request.data.get("source_amount", "")))
        p2p_rate = Decimal(str(request.data.get("p2p_rate", "")))
        if source_amount <= 0 or p2p_rate <= 0:
            raise ValueError
    except Exception:
        return Response({"error": "source_amount and p2p_rate must be positive numbers."}, status=400)

    amount_usdt = (source_amount / p2p_rate).quantize(Decimal("0.00000001"))

    record = BinanceTreasuryConversion.objects.create(
        initiated_by=request.user,
        direction=BinanceTreasuryConversion.Direction.BUY,
        source_amount=source_amount,
        source_currency=source_currency,
        settled_amount=amount_usdt,
        settled_currency="USDT",
        p2p_trader_note=trader_note,
        p2p_rate=p2p_rate,
        status=BinanceTreasuryConversion.Status.CONFIRMED,
        notes=request.data.get("notes", ""),
    )

    with db_transaction.atomic():
        treasury = PlatformTreasury.objects.select_for_update().get_or_create(asset="USDT")[0]
        treasury.balance += amount_usdt
        treasury.save(update_fields=["balance", "updated_at"])

    return Response(_serialize_conversion(record), status=201)


# ─────────────────────────────────────────────────────────────────────────
# 3. Withdraw leg — send USDT on-chain to the Indian exchange / liquidity
#    partner, debit treasury USDT
# ─────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAdminUser])
def binance_withdraw_usdt(request):
    """
    Body: { amount: "500.00", address: "T...", network: "TRX" (default),
            address_tag: "" (optional), notes: "..." (optional) }
    Confirm the network with the receiving exchange first — sending on the
    wrong chain is unrecoverable.
    """
    amount_raw   = request.data.get("amount", "")
    address      = (request.data.get("address") or "").strip()
    network      = (request.data.get("network") or "TRX").strip().upper()
    address_tag  = (request.data.get("address_tag") or "").strip()
    notes        = request.data.get("notes", "")

    if not address:
        return Response({"error": "address is required."}, status=400)
    try:
        amount = Decimal(str(amount_raw))
        if amount <= 0:
            raise ValueError
    except Exception:
        return Response({"error": "Invalid amount."}, status=400)

    try:
        with db_transaction.atomic():
            treasury = PlatformTreasury.objects.select_for_update().get_or_create(asset="USDT")[0]
            if treasury.balance < amount:
                raise ValueError(f"Insufficient treasury USDT: have {treasury.balance}, need {amount}")
            treasury.balance -= amount
            treasury.save(update_fields=["balance", "updated_at"])
    except ValueError as e:
        return Response({"error": str(e)}, status=400)

    record = BinanceTreasuryConversion.objects.create(
        initiated_by=request.user,
        direction=BinanceTreasuryConversion.Direction.WITHDRAW,
        source_amount=amount,
        source_currency="USDT",
        network=network,
        destination_address=address,
        status=BinanceTreasuryConversion.Status.PENDING,
        notes=notes,
    )

    try:
        result = binance.withdraw_usdt(address, amount, network=network, address_tag=address_tag)
    except pyrequests.exceptions.HTTPError as e:
        detail = e.response.text if e.response is not None else str(e)
        _refund_treasury_usdt(amount)
        record.status = BinanceTreasuryConversion.Status.FAILED
        record.failure_reason = detail
        record.save(update_fields=["status", "failure_reason", "updated_at"])
        return Response({"error": f"Binance: {detail}"}, status=400)
    except Exception as e:
        _refund_treasury_usdt(amount)
        record.status = BinanceTreasuryConversion.Status.FAILED
        record.failure_reason = str(e)
        record.save(update_fields=["status", "failure_reason", "updated_at"])
        return Response({"error": str(e)}, status=502)

    record.binance_withdraw_id = result.get("id", "")
    record.save(update_fields=["binance_withdraw_id", "updated_at"])

    return Response(_serialize_conversion(record))


# ─────────────────────────────────────────────────────────────────────────
# 4. Status check — polled reconciliation for the withdraw leg (Binance
#    retail API keys have no outbound webhook for Withdraw)
# ─────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAdminUser])
def binance_check_status(request, conversion_id):
    try:
        record = BinanceTreasuryConversion.objects.get(id=conversion_id)
    except BinanceTreasuryConversion.DoesNotExist:
        return Response({"error": "Not found."}, status=404)

    if record.status != BinanceTreasuryConversion.Status.PENDING:
        return Response(_serialize_conversion(record))

    if record.direction != BinanceTreasuryConversion.Direction.WITHDRAW:
        # BUY rows are created already-CONFIRMED (manual P2P entry) — nothing to poll.
        return Response(_serialize_conversion(record))

    try:
        history = binance.get_withdraw_history(coin="USDT", limit=100)
        match = next((h for h in history if h.get("id") == record.binance_withdraw_id), None)
        if match:
            wd_status = match.get("status")
            if wd_status == 6:  # completed
                record.status = BinanceTreasuryConversion.Status.CONFIRMED
                record.tx_hash = match.get("txId", "")
                record.save(update_fields=["status", "tx_hash", "updated_at"])
            elif wd_status in (1, 3, 5):  # cancelled / rejected / failure
                _refund_treasury_usdt(record.source_amount)
                record.status = BinanceTreasuryConversion.Status.FAILED
                record.failure_reason = f"Binance withdraw status={wd_status}"
                record.save(update_fields=["status", "failure_reason", "updated_at"])
    except Exception as e:
        log.error(f"[binance_check_status] failed for conversion {conversion_id}: {e}")
        return Response({"error": str(e)}, status=502)

    return Response(_serialize_conversion(record))


# ─────────────────────────────────────────────────────────────────────────
# 5. Partner confirmation — call ONLY once the Indian liquidity partner
#    has actually credited INR to the RazorpayX current account. This is
#    what unlocks razorpayx_withdraw() for payouts against this amount.
# ─────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAdminUser])
def binance_confirm_partner_inr(request, conversion_id):
    """Body: { amount_inr_confirmed: "..." }"""
    try:
        record = BinanceTreasuryConversion.objects.get(
            id=conversion_id,
            direction=BinanceTreasuryConversion.Direction.WITHDRAW,
            status=BinanceTreasuryConversion.Status.CONFIRMED,  # on-chain tx must be confirmed first
        )
    except BinanceTreasuryConversion.DoesNotExist:
        return Response({"error": "Conversion not found or on-chain withdrawal not yet confirmed."}, status=404)

    try:
        amount_inr = Decimal(str(request.data.get("amount_inr_confirmed", "")))
        if amount_inr <= 0:
            raise ValueError
    except Exception:
        return Response({"error": "amount_inr_confirmed must be a positive number."}, status=400)

    record.amount_inr_confirmed = amount_inr
    record.save(update_fields=["amount_inr_confirmed", "updated_at"])
    return Response(_serialize_conversion(record))


# ─────────────────────────────────────────────────────────────────────────
# urls.py snippet:
#
# from .binance_treasury_views import (
#     treasury_dashboard,
#     binance_record_p2p_buy,
#     binance_withdraw_usdt,
#     binance_check_status,
#     binance_confirm_partner_inr,
# )
#
# path("treasury/dashboard/",                          treasury_dashboard,         name="treasury-dashboard"),
# path("treasury/binance/p2p-buy/",                     binance_record_p2p_buy,     name="binance-p2p-buy"),
# path("treasury/binance/withdraw/",                    binance_withdraw_usdt,      name="binance-withdraw"),
# path("treasury/binance/status/<int:conversion_id>/",  binance_check_status,       name="binance-check-status"),
# path("treasury/binance/confirm-partner/<int:conversion_id>/", binance_confirm_partner_inr, name="binance-confirm-partner"),
# ─────────────────────────────────────────────────────────────────────────