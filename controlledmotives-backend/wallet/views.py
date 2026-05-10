"""
wallet/views.py
---------------
All custodial wallet API endpoints.

Endpoints:
    GET  /api/wallet/          — wallet address + internal balance
    GET  /api/wallet/balance/  — live on-chain balance via RPC
    POST /api/wallet/transfer/ — internal user-to-user transfer
    POST /api/wallet/send/     — on-chain ETH send (signs server-side)
    GET  /api/wallet/history/  — paginated transaction ledger
"""

import os
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction as db_transaction

from .binance import get_quote
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.decorators import (
    api_view,
    permission_classes,
    throttle_classes,
)
from web3 import Web3

from .models import (
    BlockchainWallet,
    WalletBalance,
    WalletTransaction,
    transfer_internal,
)
from .models import AssetBalance, get_or_create_balance
from .binance import get_quote, get_market_price

from .crypto import encrypt_key, decrypt_key
from .serializers import WalletTransactionSerializer

User = get_user_model()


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
    """
    Returns the user's custodial wallet address and internal ledger balance.
    Never returns the private key.
    """
    try:
        wallet = BlockchainWallet.objects.get(user=request.user)
    except BlockchainWallet.DoesNotExist:
        # Auto-create if somehow missed at signup
        wallet = _create_wallet_for_user(request.user)

    balance, _ = WalletBalance.objects.get_or_create(user=request.user)

    return Response({
        "address":     wallet.address,
        "balance_eth": round(balance.balance_eth, 8),
        "balance_wei": balance.balance_wei,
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
    """
    Instant internal transfer between two users.
    No gas. No blockchain. Pure DB ledger update.

    Body:
        to_username : str   — recipient's username
        amount_eth  : str   — amount in ETH (e.g. "0.05")
        note        : str   — optional memo
    """
    to_username = request.data.get("to_username", "").strip()
    amount_eth_raw = request.data.get("amount_eth", "")
    note = request.data.get("note", "")

    # Validate recipient
    if not to_username:
        return Response({"error": "to_username is required."}, status=400)

    try:
        recipient = User.objects.get(username=to_username)
    except User.DoesNotExist:
        return Response({"error": "Recipient not found."}, status=404)

    if recipient == request.user:
        return Response({"error": "Cannot transfer to yourself."}, status=400)

    # Validate amount
    try:
        amount_eth = Decimal(str(amount_eth_raw))
        if amount_eth <= 0:
            raise ValueError
    except Exception:
        return Response({"error": "Invalid amount. Must be a positive number."}, status=400)

    # Convert to wei (safe integer math)
    amount_wei = int(amount_eth * Decimal("1000000000000000000"))  # 10^18

    # Execute atomic transfer
    try:
        tx = transfer_internal(
            from_user=request.user,
            to_user=recipient,
            amount_wei=amount_wei,
            note=note,
        )
    except ValueError as e:
        return Response({"error": str(e)}, status=400)

    return Response({
        "success":    True,
        "tx_id":      tx.id,
        "from":       request.user.username,
        "to":         recipient.username,
        "amount_eth": float(amount_eth),
        "status":     tx.status,
    })



# --------------------------------------------------------------------------- #
#  On-chain send                                                               #
# --------------------------------------------------------------------------- #
from .throttles import WithdrawalThrottle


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
    from django.db.models import Q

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



# wallet/views.py

from datetime import timedelta
from django.utils import timezone
from django.core.mail import send_mail

from .models import WithdrawalOTP

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def request_withdrawal_otp(request):

    # Invalidate old OTPs
    WithdrawalOTP.objects.filter(
        user=request.user,
        used=False,
    ).update(used=True)

    code = WithdrawalOTP.generate_code()

    otp = WithdrawalOTP.objects.create(
        user=request.user,
        code=code,
        expires_at=timezone.now() + timedelta(minutes=10),
    )

    send_mail(
        subject="Your Withdrawal Verification Code",
        message=f"Your Controlled Motives withdrawal code is: {code}",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[request.user.email],
        fail_silently=False,
    )

    return Response({
        "success": True,
        "message": "Verification code sent.",
    })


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



@api_view(["POST"])
@permission_classes([IsAuthenticated])
def execute_swap(request):

    from_asset = request.data.get("from_asset")
    to_asset = request.data.get("to_asset")
    amount = request.data.get("amount")

    if not from_asset or not to_asset:
        return Response(
            {"error": "Missing assets"},
            status=400,
        )

    try:
        amount = Decimal(str(amount))

        if amount <= 0:
            raise ValueError

    except Exception:
        return Response(
            {"error": "Invalid amount"},
            status=400,
        )

    pair = f"{to_asset}{from_asset}"

    try:
        market_price = get_market_price(pair)

    except Exception as e:
        return Response(
            {"error": f"Price fetch failed: {str(e)}"},
            status=500,
        )

    spread_percent = Decimal("1.5")
    spread_multiplier = spread_percent / Decimal("100")

    effective_price = Decimal(
        str(market_price)
    ) * (
          Decimal("1") + spread_multiplier
  )

    received_amount = amount / effective_price

    try:

        with db_transaction.atomic():

            from_balance = get_or_create_balance(
                request.user,
                from_asset,
            )

            to_balance = get_or_create_balance(
                request.user,
                to_asset,
            )

            from_balance.debit(amount)

            to_balance.credit(received_amount)

    except ValueError as e:

        return Response(
            {"error": str(e)},
            status=400,
        )

    return Response({
        "success": True,
        "from_asset": from_asset,
        "to_asset": to_asset,
        "spent": str(amount),
        "received": str(round(received_amount, 8)),
        "price": str(round(effective_price, 2)),
    })
