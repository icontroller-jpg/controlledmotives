"""
wallet/views.py
---------------
All custodial wallet API endpoints.

Endpoints:
    GET  /api/wallet/                  — wallet address + internal balance
    GET  /api/wallet/balance/          — live on-chain balance via RPC
    POST /api/wallet/transfer/         — internal user-to-user transfer
    POST /api/wallet/send/             — on-chain ETH send (signs server-side)
    GET  /api/wallet/history/          — paginated transaction ledger
    POST /api/wallet/otp/request/      — request withdrawal OTP
    GET  /api/wallet/swap/quote/       — get a swap quote
    POST /api/wallet/swap/execute/     — execute a swap
    POST /api/art/buy/                 — buy an artwork (internal ledger settlement)
"""

import os
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction as db_transaction
from django.db.models import Q
from django.utils import timezone

from rest_framework.decorators import (
    api_view,
    permission_classes,
    throttle_classes,
)
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from web3 import Web3

from profiles.emails import send_otp_email, EmailSendError
from profiles.models import Post

from .binance import get_quote, get_market_price
from .crypto import encrypt_key, decrypt_key
from .models import (
    AssetBalance,
    ArtSale,
    BlockchainWallet,
    PLATFORM_FEE_PERCENT,
    WalletBalance,
    WalletTransaction,
    WithdrawalOTP,
    credit_treasury,
    get_or_create_balance,
    get_treasury_user,
    transfer_internal,
)
from .serializers import WalletTransactionSerializer
from .throttles import WithdrawalThrottle, WithdrawalOTPThrottle

User = get_user_model()


class InsufficientFundsError(ValueError):
    """Raised by settle_art_sale when the buyer cannot cover the price."""


# --------------------------------------------------------------------------- #
#  Web3 connection                                                             #
# --------------------------------------------------------------------------- #

def _get_w3() -> Web3:
    rpc_url = os.environ.get(
        "ETH_RPC_URL",
        "https://mainnet.infura.io/v3/YOUR_INFURA_KEY",
    )
    return Web3(Web3.HTTPProvider(rpc_url))


# --------------------------------------------------------------------------- #
#  Wallet info                                                                 #
# --------------------------------------------------------------------------- #

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def wallet_info(request):
    try:
        wallet = BlockchainWallet.objects.get(user=request.user)
    except BlockchainWallet.DoesNotExist:
        wallet = _create_wallet_for_user(request.user)

    # Primary: USD balance
    usd_balance = get_or_create_balance(request.user, "USD")

    # Secondary: ETH internal ledger
    eth_balance, _ = WalletBalance.objects.get_or_create(user=request.user)

    # Live ETH price for display conversion
    try:
        eth_price = get_market_price("ETHUSDT")
    except Exception:
        eth_price = None

    return Response({
        "address": wallet.address,
        "usd_balance": str(usd_balance.balance),  # "$42.00"
        "eth_balance": eth_balance.balance_eth,  # secondary
        "eth_price_usd": eth_price,  # for frontend conversion
    })


# --------------------------------------------------------------------------- #
#  Live on-chain balance                                                       #
# --------------------------------------------------------------------------- #

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def wallet_balance_onchain(request):
    """
    Fetches live balance from the blockchain via RPC.
    Slower than wallet_info — use only when the user needs real-time.
    """
    try:
        wallet = BlockchainWallet.objects.get(user=request.user)
    except BlockchainWallet.DoesNotExist:
        return Response({"error": "Wallet not found."}, status=404)

    try:
        w3 = _get_w3()
        balance_wei = w3.eth.get_balance(wallet.address)
        balance_eth = w3.from_wei(balance_wei, "ether")
    except Exception as e:
        return Response({"error": f"RPC error: {str(e)}"}, status=502)

    return Response({
        "address":     wallet.address,
        "balance_eth": float(round(balance_eth, 8)),
        "balance_wei": str(balance_wei),
        "source":      "onchain",
    })


# --------------------------------------------------------------------------- #
#  Internal transfer                                                           #
# --------------------------------------------------------------------------- #

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def wallet_transfer(request):
    to_username   = request.data.get("to_username", "").strip()
    amount_usd    = request.data.get("amount_usd")   # ← USD now
    note          = request.data.get("note", "")

    try:
        amount_usd = Decimal(str(amount_usd))
        if amount_usd <= 0:
            raise ValueError
    except Exception:
        return Response({"error": "Invalid amount."}, status=400)

    try:
        recipient = User.objects.get(username=to_username)
    except User.DoesNotExist:
        return Response({"error": "Recipient not found."}, status=404)

    if recipient == request.user:
        return Response({"error": "Cannot send to yourself."}, status=400)

    with db_transaction.atomic():
        sender_bal    = get_or_create_balance(request.user, "USD")
        receiver_bal  = get_or_create_balance(recipient, "USD")
        sender_bal.debit(amount_usd)      # raises ValueError if broke
        receiver_bal.credit(amount_usd)

    return Response({
        "success":     True,
        "to":          recipient.username,
        "amount_usd":  str(amount_usd),
    })


# --------------------------------------------------------------------------- #
#  On-chain send                                                               #
# --------------------------------------------------------------------------- #

@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([WithdrawalThrottle])
def wallet_send_onchain(request):
    """
    Sign and broadcast an on-chain ETH transaction.
    Private key is decrypted in memory and never logged or returned.

    Body:
        to_address  : str  — recipient 0x address
        amount_eth  : str  — amount in ETH
        otp         : str  — withdrawal verification code
    """

    to_address = request.data.get("to_address", "").strip()
    amount_eth_raw = request.data.get("amount_eth", "")
    otp_code = request.data.get("otp", "").strip()

    # Validate address
    if not to_address:
        return Response({"error": "to_address is required."}, status=400)

    w3 = _get_w3()

    if not w3.is_address(to_address):
        return Response({"error": "Invalid Ethereum address."}, status=400)

    to_address = w3.to_checksum_address(to_address)

    # Validate amount
    try:
        amount_eth = Decimal(str(amount_eth_raw))

        if amount_eth <= 0:
            raise ValueError

    except Exception:
        return Response(
            {"error": "Invalid amount."},
            status=400,
        )

    amount_wei = int(
        amount_eth * Decimal("1000000000000000000")
    )

    # ------------------------------------------------------------------- #
    # Validate OTP                                                        #
    # ------------------------------------------------------------------- #

    if not otp_code:
        return Response(
            {"error": "OTP is required."},
            status=400,
        )

    otp = (
        WithdrawalOTP.objects
        .filter(
            user=request.user,
            code=otp_code,
            used=False,
        )
        .order_by("-created_at")
        .first()
    )

    if not otp or not otp.is_valid():
        return Response(
            {"error": "Invalid or expired OTP."},
            status=400,
        )

    # Mark OTP as used immediately
    otp.used = True
    otp.save(update_fields=["used"])

    # ------------------------------------------------------------------- #
    # Fetch wallet                                                        #
    # ------------------------------------------------------------------- #

    try:
        wallet = BlockchainWallet.objects.get(
            user=request.user
        )

    except BlockchainWallet.DoesNotExist:
        return Response(
            {"error": "Wallet not found."},
            status=404,
        )

    # ------------------------------------------------------------------- #
    # Create pending transaction record                                   #
    # ------------------------------------------------------------------- #

    tx_record = WalletTransaction.objects.create(
        from_user=request.user,
        to_address=to_address,
        amount_wei=str(amount_wei),
        tx_type=WalletTransaction.TxType.WITHDRAW,
        status=WalletTransaction.TxStatus.PENDING,
    )

    # ------------------------------------------------------------------- #
    # Decrypt key, sign, broadcast                                        #
    # ------------------------------------------------------------------- #

    try:
        private_key = wallet.get_private_key()

        nonce = w3.eth.get_transaction_count(
            wallet.address,
            "pending",
        )

        gas_price = w3.eth.gas_price

        tx_dict = {
            "nonce": nonce,
            "to": to_address,
            "value": amount_wei,
            "gas": 21000,
            "gasPrice": gas_price,
            "chainId": w3.eth.chain_id,
        }

        signed = w3.eth.account.sign_transaction(
            tx_dict,
            private_key=private_key,
        )

        tx_hash = w3.eth.send_raw_transaction(
            signed.raw_transaction
        )

        tx_record.tx_hash = tx_hash.hex()

        tx_record.status = (
            WalletTransaction.TxStatus.CONFIRMED
        )

        tx_record.save(
            update_fields=[
                "tx_hash",
                "status",
                "updated_at",
            ]
        )

    except Exception as e:

        tx_record.status = (
            WalletTransaction.TxStatus.FAILED
        )

        tx_record.note = str(e)

        tx_record.save(
            update_fields=[
                "status",
                "note",
                "updated_at",
            ]
        )

        return Response(
            {
                "error": f"Transaction failed: {str(e)}"
            },
            status=500,
        )

    finally:
        # Explicitly clear key reference
        private_key = None  # noqa

    return Response({
        "success": True,
        "tx_hash": tx_record.tx_hash,
        "tx_id": tx_record.id,
        "to": to_address,
        "amount_eth": float(amount_eth),
        "status": tx_record.status,
    })


# --------------------------------------------------------------------------- #
#  Transaction history                                                         #
# --------------------------------------------------------------------------- #

class WalletPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def wallet_history(request):
    """
    Returns paginated transaction history for the current user
    (both sends and receives).
    """
    txs = WalletTransaction.objects.filter(
        Q(from_user=request.user) | Q(to_user=request.user)
    ).order_by("-created_at")

    paginator = WalletPagination()
    page = paginator.paginate_queryset(txs, request)
    serializer = WalletTransactionSerializer(page, many=True, context={"request": request})
    return paginator.get_paginated_response(serializer.data)


# --------------------------------------------------------------------------- #
#  Internal: create wallet for a user                                          #
# --------------------------------------------------------------------------- #

def _create_wallet_for_user(user) -> BlockchainWallet:
    """
    Generate a new Ethereum wallet for the given user.
    Private key is encrypted immediately — never stored in plaintext.
    Called by the post_save signal and wallet_info if wallet is missing.
    """
    from eth_account import Account

    acct = Account.create()
    encrypted = encrypt_key(acct.key.hex())

    wallet = BlockchainWallet.objects.create(
        user=user,
        address=acct.address,
        encrypted_private_key=encrypted,
    )
    # Also initialise a zero balance ledger entry
    WalletBalance.objects.get_or_create(user=user)

    return wallet


# --------------------------------------------------------------------------- #
#  Withdrawal OTP request                                                      #
# --------------------------------------------------------------------------- #

@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([WithdrawalOTPThrottle])
def request_withdrawal_otp(request):
    """
    Issues a fresh withdrawal OTP and emails it via the bounded Resend
    helper. send_otp_email raises EmailSendError on timeout/failure —
    we surface that as a 502 rather than claiming success, since the
    caller can't retry a code they never received.
    """

    # Invalidate old OTPs
    WithdrawalOTP.objects.filter(
        user=request.user,
        used=False,
    ).update(used=True)

    code = WithdrawalOTP.generate_code()

    WithdrawalOTP.objects.create(
        user=request.user,
        code=code,
        expires_at=timezone.now() + timedelta(minutes=10),
    )

    try:
        send_otp_email(request.user, code)
    except EmailSendError:
        return Response(
            {"error": "Could not send verification code. Please try again."},
            status=502,
        )

    return Response({
        "success": True,
        "message": "Verification code sent.",
    })


# --------------------------------------------------------------------------- #
#  Swap quote                                                                  #
# --------------------------------------------------------------------------- #

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_swap_quote(request):

    symbol = request.GET.get(
        "symbol",
        "ETHUSDT",
    )

    side = request.GET.get(
        "side",
        "buy",
    )

    try:
        quote = get_quote(
            symbol=symbol,
            side=side,
            spread_percent=1.5,
        )

        return Response({
            "success": True,
            "quote": quote,
        })

    except Exception as e:

        return Response(
            {"error": str(e)},
            status=500,
        )


# =========================================================================== #
#  Internal settlement helper                                                  #
# =========================================================================== #

def settle_art_sale(
        buyer,
        post: "Post",
        asset: str,
) -> ArtSale:
    """
    Atomically settle an artwork purchase in the internal ledger.

    Steps:
        1. Lock buyer, seller, and treasury AssetBalance rows.
        2. Debit buyer the full gross amount.
        3. Credit seller their net share (gross - fee).
        4. Credit TREASURY the platform fee.
        5. Write an ArtSale record.
        6. Mark the Post as sold.

    Returns the saved ArtSale instance.
    Raises InsufficientFundsError if buyer has insufficient funds.
    Raises ValueError for other invalid states (e.g. bad price).
    """
    seller = post.user
    gross_amount = Decimal(str(post.min_price_eth or post.price or "0"))

    if gross_amount <= 0:
        raise ValueError("Artwork has no valid price.")

    fee_percent = PLATFORM_FEE_PERCENT
    platform_fee = (gross_amount * fee_percent / Decimal("100")).quantize(Decimal("0.000000000000000001"))
    seller_amount = gross_amount - platform_fee

    treasury = get_treasury_user()

    with db_transaction.atomic():
        # ── Lock all three balance rows in a deterministic order ───────── #
        # Ordering by user PK prevents deadlocks when two concurrent buys
        # involve the same parties in opposite order.
        participants = sorted(
            [buyer, seller, treasury],
            key=lambda u: u.pk,
        )
        locked_balances = {
            u.pk: AssetBalance.objects
            .select_for_update()
            .get_or_create(user=u, asset=asset)[0]
            for u in participants
        }

        buyer_bal = locked_balances[buyer.pk]
        seller_bal = locked_balances[seller.pk]
        treasury_bal = locked_balances[treasury.pk]

        # ── Check and debit buyer ──────────────────────────────────────── #
        if buyer_bal.balance < gross_amount:
            raise InsufficientFundsError(
                f"Balance {buyer_bal.balance} {asset} < {gross_amount} {asset} required."
            )

        buyer_bal.debit(gross_amount)

        # ── Credit seller ──────────────────────────────────────────────── #
        seller_bal.credit(seller_amount)

        # ── Credit treasury ────────────────────────────────────────────── #
        treasury_bal.credit(platform_fee)

        # ── Record the sale ────────────────────────────────────────────── #
        sale = ArtSale.objects.create(
            buyer=buyer,
            seller=seller,
            post=post,
            asset=asset,
            gross_amount=gross_amount,
            platform_fee=platform_fee,
            seller_amount=seller_amount,
            fee_percent=fee_percent,
        )

        # ── Mark artwork as sold ───────────────────────────────────────── #
        post.is_for_sale = False
        post.mint_status = "minted"
        post.buyer = buyer
        post.save(update_fields=["is_for_sale", "mint_status", "buyer"])

    return sale


# =========================================================================== #
#  Buy artwork endpoint                                                        #
# =========================================================================== #

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def buy_artwork(request):
    """
    POST /api/art/buy/

    Body:
        artwork_id  : int   — ID of the Post to purchase
        asset       : str   — asset to pay with, e.g. "ETH" or "USD"

    Success:
        {
            "success":       true,
            "sale_id":       42,
            "gross_amount":  "1.000000000000000000",
            "platform_fee":  "0.050000000000000000",
            "seller_amount": "0.950000000000000000",
            "asset":         "ETH"
        }

    Insufficient funds:
        HTTP 402
        { "requires_topup": true, "asset": "ETH", "required": "1.0", "available": "0.3" }

    Other errors:
        HTTP 400 / 404
    """
    artwork_id = request.data.get("artwork_id")
    asset = (request.data.get("asset") or "ETH").upper().strip()

    # ── Validate inputs ────────────────────────────────────────────────── #
    if not artwork_id:
        return Response({"error": "artwork_id is required."}, status=400)

    if not asset:
        return Response({"error": "asset is required."}, status=400)

    # ── Fetch artwork ──────────────────────────────────────────────────── #
    try:
        post = Post.objects.select_related("user").get(pk=artwork_id)
    except Post.DoesNotExist:
        return Response({"error": "Artwork not found."}, status=404)

    if not post.is_for_sale:
        return Response({"error": "Artwork is no longer available."}, status=400)

    if post.user == request.user:
        return Response({"error": "You cannot buy your own artwork."}, status=400)

    # ── Quick balance pre-check (non-locking, for fast feedback) ──────── #
    buyer_bal = get_or_create_balance(request.user, asset)
    gross_amount = Decimal(str(post.min_price_eth or post.price or "0"))

    if buyer_bal.balance < gross_amount:
        return Response(
            {
                "requires_topup": True,
                "asset": asset,
                "required": str(gross_amount),
                "available": str(buyer_bal.balance),
            },
            status=402,
        )

    # ── Atomic settlement ─────────────────────────────────────────────── #
    try:
        sale = settle_art_sale(
            buyer=request.user,
            post=post,
            asset=asset,
        )
    except InsufficientFundsError:
        # Race condition: balance changed between pre-check and lock
        buyer_bal.refresh_from_db()
        return Response(
            {
                "requires_topup": True,
                "asset": asset,
                "required": str(gross_amount),
                "available": str(buyer_bal.balance),
            },
            status=402,
        )
    except ValueError as e:
        return Response({"error": str(e)}, status=400)
    except Exception as e:
        return Response({"error": f"Settlement failed: {str(e)}"}, status=500)

    return Response(
        {
            "success": True,
            "sale_id": sale.pk,
            "gross_amount": str(sale.gross_amount),
            "platform_fee": str(sale.platform_fee),
            "seller_amount": str(sale.seller_amount),
            "asset": sale.asset,
        },
        status=200,
    )


# =========================================================================== #
#  execute_swap                                                                #
# =========================================================================== #

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def execute_swap(request):
    """
    POST /api/wallet/swap/execute/

    Body:
        from_asset : str
        to_asset   : str
        amount     : str (Decimal-safe)
    """
    from_asset = request.data.get("from_asset")
    to_asset = request.data.get("to_asset")
    amount = request.data.get("amount")

    if not from_asset or not to_asset:
        return Response({"error": "Missing assets"}, status=400)

    try:
        amount = Decimal(str(amount))
        if amount <= 0:
            raise ValueError
    except Exception:
        return Response({"error": "Invalid amount"}, status=400)

    pair = f"{to_asset}{from_asset}"

    try:
        market_price = get_market_price(pair)
    except Exception as e:
        return Response({"error": f"Price fetch failed: {str(e)}"}, status=500)

    spread_percent = Decimal("1.5")
    spread_multiplier = spread_percent / Decimal("100")
    effective_price = Decimal(str(market_price)) * (Decimal("1") + spread_multiplier)
    received_amount = amount / effective_price

    # ── Spread profit = what the platform earns on this swap ──────────── #
    fair_received = amount / Decimal(str(market_price))
    spread_profit = (fair_received - received_amount).quantize(Decimal("0.000000000000000001"))

    try:
        with db_transaction.atomic():
            from_balance = (
                AssetBalance.objects
                .select_for_update()
                .get_or_create(user=request.user, asset=from_asset)[0]
            )
            to_balance = (
                AssetBalance.objects
                .select_for_update()
                .get_or_create(user=request.user, asset=to_asset)[0]
            )

            from_balance.debit(amount)
            to_balance.credit(received_amount)

            # ── Treasury gets the spread profit ───────────────────────── #
            if spread_profit > 0:
                treasury = get_treasury_user()
                treasury_bal = (
                    AssetBalance.objects
                    .select_for_update()
                    .get_or_create(user=treasury, asset=to_asset)[0]
                )
                treasury_bal.credit(spread_profit)

    except ValueError as e:
        return Response({"error": str(e)}, status=400)

    return Response(
        {
            "success": True,
            "from_asset": from_asset,
            "to_asset": to_asset,
            "spent": str(amount),
            "received": str(round(received_amount, 8)),
            "price": str(round(effective_price, 2)),
            "spread_profit": str(spread_profit),  # informational
        }
    )