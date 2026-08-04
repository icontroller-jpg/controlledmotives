"""
wallet/binance_treasury_views.py
---------------------------------
Staff-only treasury bridge: Paynow (ZW) settlement -> Binance Convert
(fiat-pegged balance -> USDT) -> Binance Withdraw (USDT on-chain to the
Indian exchange / liquidity partner) -> later reconciled against
RazorpayX INR payouts.

Every endpoint here is staff-initiated but API-executed: the click
triggers a real Binance API call, and the result (success or failure)
is recorded on a BinanceTreasuryConversion row for audit.

Mount in wallet/urls.py — see snippet at the bottom of this file.
"""

import logging
from decimal import Decimal

import requests as pyrequests
from django.db import transaction as db_transaction
from django.conf import settings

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

def _get_or_create_treasury(asset: str) -> PlatformTreasury:
    treasury, _ = PlatformTreasury.objects.get_or_create(asset=asset)
    return treasury


def _serialize_conversion(c: BinanceTreasuryConversion) -> dict:
    return {
        "id":                   c.id,
        "direction":            c.direction,
        "source_amount":        str(c.source_amount),
        "source_currency":      c.source_currency,
        "settled_amount":       str(c.settled_amount) if c.settled_amount is not None else None,
        "settled_currency":     c.settled_currency,
        "network":              c.network,
        "destination_address":  c.destination_address,
        "tx_hash":              c.tx_hash,
        "binance_quote_id":     c.binance_quote_id,
        "binance_order_id":     c.binance_order_id,
        "binance_withdraw_id":  c.binance_withdraw_id,
        "status":               c.status,
        "failure_reason":       c.failure_reason,
        "notes":                c.notes,
        "created_at":           c.created_at.isoformat(),
        "updated_at":           c.updated_at.isoformat(),
    }


# ─────────────────────────────────────────────────────────────────────────
# 1. Dashboard — treasury balances + recent conversions + live Binance
#    account snapshot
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

    return Response({
        "platform_treasury": [
            {"asset": t.asset, "balance": str(t.balance)} for t in treasury_rows
        ],
        "binance_live_balances": live_balances,
        "recent_conversions": [_serialize_conversion(c) for c in recent],
    })


# ─────────────────────────────────────────────────────────────────────────
# 2. Buy leg, step 1 — get a Convert quote (expires in ~10s, must be
#    accepted immediately in step 2)
# ─────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAdminUser])
def binance_convert_quote(request):
    """
    Body: { from_asset: "USD", amount: "500.00", to_asset: "USDT" (optional, default USDT) }
    Returns the raw Binance quote — staff reviews the rate, then POSTs
    quoteId to binance_convert_confirm within the validity window.
    """
    from_asset = (request.data.get("from_asset") or "").strip().upper()
    to_asset   = (request.data.get("to_asset") or "USDT").strip().upper()
    amount_raw = request.data.get("amount", "")

    if not from_asset:
        return Response({"error": "from_asset is required."}, status=400)
    try:
        amount = Decimal(str(amount_raw))
        if amount <= 0:
            raise ValueError
    except Exception:
        return Response({"error": "Invalid amount."}, status=400)

    try:
        quote = binance.get_convert_quote(from_asset, to_asset, amount)
    except pyrequests.exceptions.HTTPError as e:
        detail = e.response.text if e.response is not None else str(e)
        log.error(f"[binance_convert_quote] Binance rejected quote: {detail}")
        return Response({"error": f"Binance: {detail}"}, status=400)
    except Exception as e:
        return Response({"error": str(e)}, status=502)

    return Response(quote)


# ─────────────────────────────────────────────────────────────────────────
# 3. Buy leg, step 2 — accept the quote, record it, credit treasury USDT
# ─────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAdminUser])
def binance_convert_confirm(request):
    """
    Body: { quote_id: "...", from_asset: "USD", amount: "500.00", notes: "..." (optional) }
    from_asset/amount are re-sent (not trusted from the quote step) purely
    for the audit record — Binance is the source of truth on settled amount.
    """
    quote_id   = (request.data.get("quote_id") or "").strip()
    from_asset = (request.data.get("from_asset") or "").strip().upper()
    amount_raw = request.data.get("amount", "")
    notes      = request.data.get("notes", "")

    if not quote_id or not from_asset:
        return Response({"error": "quote_id and from_asset are required."}, status=400)
    try:
        amount = Decimal(str(amount_raw))
    except Exception:
        return Response({"error": "Invalid amount."}, status=400)

    record = BinanceTreasuryConversion.objects.create(
        initiated_by=request.user,
        direction=BinanceTreasuryConversion.Direction.BUY,
        source_amount=amount,
        source_currency=from_asset,
        binance_quote_id=quote_id,
        status=BinanceTreasuryConversion.Status.PENDING,
        notes=notes,
    )

    try:
        result = binance.accept_convert_quote(quote_id)
    except pyrequests.exceptions.HTTPError as e:
        detail = e.response.text if e.response is not None else str(e)
        record.status = BinanceTreasuryConversion.Status.FAILED
        record.failure_reason = detail
        record.save(update_fields=["status", "failure_reason", "updated_at"])
        return Response({"error": f"Binance: {detail}"}, status=400)
    except Exception as e:
        record.status = BinanceTreasuryConversion.Status.FAILED
        record.failure_reason = str(e)
        record.save(update_fields=["status", "failure_reason", "updated_at"])
        return Response({"error": str(e)}, status=502)

    order_id = result.get("orderId", "")
    order_status = result.get("orderStatus", "PROCESS")
    record.binance_order_id = order_id

    if order_status == "SUCCESS":
        # toAmount isn't in the accept response on all Binance API versions —
        # confirm the settled amount via orderStatus if not present here.
        settled = result.get("toAmount")
        if settled is None:
            try:
                status_data = binance.get_convert_order_status(order_id)
                settled = status_data.get("toAmount")
            except Exception as e:
                log.warning(f"[binance_convert_confirm] could not fetch settled amount for {order_id}: {e}")

        record.status = BinanceTreasuryConversion.Status.CONFIRMED
        record.settled_currency = "USDT"
        if settled is not None:
            record.settled_amount = Decimal(str(settled))
            with db_transaction.atomic():
                treasury = PlatformTreasury.objects.select_for_update().get_or_create(asset="USDT")[0]
                treasury.balance += record.settled_amount
                treasury.save(update_fields=["balance", "updated_at"])
        record.save(update_fields=["status", "binance_order_id", "settled_amount", "settled_currency", "updated_at"])
    elif order_status == "PROCESS":
        record.status = BinanceTreasuryConversion.Status.PENDING
        record.save(update_fields=["status", "binance_order_id", "updated_at"])
    else:
        record.status = BinanceTreasuryConversion.Status.FAILED
        record.failure_reason = f"Binance orderStatus={order_status}"
        record.save(update_fields=["status", "binance_order_id", "failure_reason", "updated_at"])

    return Response(_serialize_conversion(record))


# ─────────────────────────────────────────────────────────────────────────
# 4. Withdraw leg — send USDT on-chain to the Indian exchange / liquidity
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

    # ── Debit treasury USDT up front, refund on failure — same pattern as
    # razorpayx_withdraw's balance debit/refund. ──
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


def _refund_treasury_usdt(amount: Decimal):
    try:
        with db_transaction.atomic():
            treasury = PlatformTreasury.objects.select_for_update().get_or_create(asset="USDT")[0]
            treasury.balance += amount
            treasury.save(update_fields=["balance", "updated_at"])
    except Exception:
        log.error(f"TREASURY REFUND FAILED for {amount} USDT — reconcile manually.")


# ─────────────────────────────────────────────────────────────────────────
# 5. Status check — Binance has no outbound webhook for Convert/Withdraw
#    on retail API keys, so this is a manual/polled reconciliation endpoint
#    instead. Call it from staff UI or wire it to a periodic task.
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

    try:
        if record.direction == BinanceTreasuryConversion.Direction.BUY:
            status_data = binance.get_convert_order_status(record.binance_order_id)
            order_status = status_data.get("orderStatus")
            if order_status == "SUCCESS":
                settled = status_data.get("toAmount")
                record.status = BinanceTreasuryConversion.Status.CONFIRMED
                record.settled_currency = "USDT"
                if settled is not None:
                    record.settled_amount = Decimal(str(settled))
                    with db_transaction.atomic():
                        treasury = PlatformTreasury.objects.select_for_update().get_or_create(asset="USDT")[0]
                        treasury.balance += record.settled_amount
                        treasury.save(update_fields=["balance", "updated_at"])
                record.save(update_fields=["status", "settled_amount", "settled_currency", "updated_at"])
            elif order_status == "FAIL":
                record.status = BinanceTreasuryConversion.Status.FAILED
                record.failure_reason = "Binance orderStatus=FAIL"
                record.save(update_fields=["status", "failure_reason", "updated_at"])

        else:  # WITHDRAW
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
# urls.py snippet — replace the circle_treasury_views import block with:
#
# from .binance_treasury_views import (
#     treasury_dashboard,
#     binance_convert_quote,
#     binance_convert_confirm,
#     binance_withdraw_usdt,
#     binance_check_status,
# )
#
# path("treasury/dashboard/",                treasury_dashboard,        name="treasury-dashboard"),
# path("treasury/binance/convert/quote/",    binance_convert_quote,     name="binance-convert-quote"),
# path("treasury/binance/convert/confirm/",  binance_convert_confirm,   name="binance-convert-confirm"),
# path("treasury/binance/withdraw/",         binance_withdraw_usdt,     name="binance-withdraw"),
# path("treasury/binance/status/<int:conversion_id>/", binance_check_status, name="binance-check-status"),
# ─────────────────────────────────────────────────────────────────────────