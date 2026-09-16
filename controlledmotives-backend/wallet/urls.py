"""
wallet/urls.py
--------------

Mount in your main urls.py:

    path("api/wallet/", include("wallet.urls")),

Routes:
    /api/wallet/                         wallet info
    /api/wallet/balance/                 on-chain balance
    /api/wallet/transfer/                internal transfer
    /api/wallet/send/                    on-chain send
    /api/wallet/history/                 wallet history

    Stripe payout (legacy compatibility stub only — see payout_views.py):
    /api/wallet/payout/setup-intent/

    RazorpayX bank / UPI payout:
    /api/wallet/payout/bank-accounts/
    /api/wallet/payout/bank-accounts/add/
    /api/wallet/payout/bank-accounts/<id>/
    /api/wallet/payout/razorpayx/withdraw/
    /api/wallet/payout/razorpayx/webhook/

    Treasury (Paynow -> manual P2P buy -> Binance withdraw -> partner
    INR confirmation -> unlocks RazorpayX payouts):
    /api/wallet/treasury/dashboard/
    /api/wallet/treasury/binance/p2p-buy/
    /api/wallet/treasury/binance/withdraw/
    /api/wallet/treasury/binance/status/<id>/
    /api/wallet/treasury/binance/confirm-partner/<id>/

    Withdrawal OTP:
    /api/wallet/otp/request/

    Artwork:
    /api/wallet/art/buy/

    Deposits:
    /api/wallet/deposit/create/
    /api/wallet/deposit/status/
    /api/wallet/deposit/webhook/
    /api/wallet/deposit/paynow/webhook/

    Swap:
    /api/wallet/quote/
    /api/wallet/swap/

    Transactions:
    /api/wallet/transactions/
"""

from django.urls import path

from . import views

# ---------------------------------------------------------------------------
# Stripe payout — legacy compatibility stub only.
#
# payout_attach_card / payout_cards_list / payout_card_delete /
# payout_withdraw were removed from payout_views.py (Stripe Connect cannot
# onboard IN connected accounts from an AE-registered platform account).
# payout_setup_intent is kept only so an old/cached frontend build hitting
# this route gets a clean redirect message instead of a 500.
# ---------------------------------------------------------------------------

from .payout_views import payout_setup_intent

# ---------------------------------------------------------------------------
# RazorpayX bank / UPI payout
# ---------------------------------------------------------------------------

from .razorpayx_views import (
    payout_bank_accounts_list,
    payout_bank_account_add,
    payout_bank_account_delete,
    razorpayx_withdraw,
    razorpayx_webhook,
)

# ---------------------------------------------------------------------------
# Binance treasury
#
# Buy leg is manual-entry (staff executes the trade by hand on Binance
# P2P and logs the rate) — Binance Convert doesn't apply here, since the
# source funds are never a Binance balance to begin with (they're sitting
# in a Zimbabwe bank account until the P2P trade itself moves them).
# ---------------------------------------------------------------------------

from .binance_treasury_views import (
    treasury_dashboard,
    binance_record_p2p_buy,
    binance_withdraw_usdt,
    binance_check_status,
    binance_confirm_partner_inr,
)

# ---------------------------------------------------------------------------
# Wallet views
# ---------------------------------------------------------------------------

from .views import (
    request_withdrawal_otp,
    buy_artwork,
)

# ---------------------------------------------------------------------------
# Deposit views
# ---------------------------------------------------------------------------

from .deposit_views import (
    deposit_create,
    deposit_status,
    deposit_webhook,
    paynow_webhook,
)


urlpatterns = [

    # =======================================================================
    # WALLET
    # =======================================================================

    path(
        "",
        views.wallet_info,
        name="wallet-info",
    ),

    path(
        "balance/",
        views.wallet_balance_onchain,
        name="wallet-balance-onchain",
    ),

    path(
        "transfer/",
        views.wallet_transfer,
        name="wallet-transfer",
    ),

    path(
        "send/",
        views.wallet_send_onchain,
        name="wallet-send-onchain",
    ),

    path(
        "history/",
        views.wallet_history,
        name="wallet-history",
    ),


    # =======================================================================
    # STRIPE PAYOUT — legacy compatibility stub only
    #
    # NOTE:
    # Stripe Connect cannot be used for Indian bank/UPI payouts from this
    # platform account (AE-registered platform cannot create IN connected
    # accounts). Card attach/list/delete/withdraw routes were removed along
    # with their view functions in payout_views.py. This route is kept so
    # an old/cached frontend build gets a clean JSON message pointing at
    # RazorpayX instead of a 500 or 404.
    # =======================================================================

    path(
        "payout/setup-intent/",
        payout_setup_intent,
        name="payout-setup-intent",
    ),


    # =======================================================================
    # RAZORPAYX BANK / UPI PAYOUT
    #
    # Bank account:
    # POST /api/wallet/payout/bank-accounts/add/
    #
    # UPI:
    # POST /api/wallet/payout/bank-accounts/add/
    #
    # Withdrawal:
    # POST /api/wallet/payout/razorpayx/withdraw/
    #
    # Webhook:
    # POST /api/wallet/payout/razorpayx/webhook/
    # =======================================================================

    path(
        "payout/bank-accounts/",
        payout_bank_accounts_list,
        name="payout-bank-accounts",
    ),

    path(
        "payout/bank-accounts/add/",
        payout_bank_account_add,
        name="payout-bank-account-add",
    ),

    path(
        "payout/bank-accounts/<int:account_id>/",
        payout_bank_account_delete,
        name="payout-bank-account-delete",
    ),

    path(
        "payout/razorpayx/withdraw/",
        razorpayx_withdraw,
        name="razorpayx-withdraw",
    ),

    path(
        "payout/razorpayx/webhook/",
        razorpayx_webhook,
        name="razorpayx-webhook",
    ),


    # =======================================================================
    # BINANCE TREASURY
    #
    # Staff / treasury operations:
    #
    # Paynow -> Zim bank -> manual P2P buy (logged) -> Binance withdraw
    # (USDT on-chain) -> partner confirms INR credited -> unlocks
    # RazorpayX payouts against that confirmed amount.
    # =======================================================================

    path(
        "treasury/dashboard/",
        treasury_dashboard,
        name="treasury-dashboard",
    ),

    path(
        "treasury/binance/p2p-buy/",
        binance_record_p2p_buy,
        name="binance-p2p-buy",
    ),

    path(
        "treasury/binance/withdraw/",
        binance_withdraw_usdt,
        name="binance-withdraw",
    ),

    path(
        "treasury/binance/status/<int:conversion_id>/",
        binance_check_status,
        name="binance-check-status",
    ),

    path(
        "treasury/binance/confirm-partner/<int:conversion_id>/",
        binance_confirm_partner_inr,
        name="binance-confirm-partner",
    ),


    # =======================================================================
    # WITHDRAWAL OTP
    # =======================================================================

    path(
        "otp/request/",
        request_withdrawal_otp,
        name="withdrawal-otp",
    ),


    # =======================================================================
    # ARTWORK PURCHASE
    #
    # Because this file is mounted at:
    #
    #     /api/wallet/
    #
    # this route becomes:
    #
    #     /api/wallet/art/buy/
    #
    # If your frontend calls /api/art/buy/, that endpoint belongs in your
    # main URL configuration instead.
    # =======================================================================

    path(
        "art/buy/",
        buy_artwork,
        name="buy-artwork",
    ),


    # =======================================================================
    # DEPOSITS
    # =======================================================================

    path(
        "deposit/create/",
        deposit_create,
        name="deposit-create",
    ),

    path(
        "deposit/status/",
        deposit_status,
        name="deposit-status",
    ),

    path(
        "deposit/webhook/",
        deposit_webhook,
        name="deposit-webhook",
    ),

    path(
        "deposit/paynow/webhook/",
        paynow_webhook,
        name="paynow-webhook",
    ),


    # =======================================================================
    # SWAP
    # =======================================================================

    path(
        "quote/",
        views.get_swap_quote,
        name="wallet-quote",
    ),

    path(
        "swap/",
        views.execute_swap,
        name="wallet-swap",
    ),


    # =======================================================================
    # TRANSACTIONS
    # =======================================================================

    path(
        "transactions/",
        views.wallet_history,
        name="wallet-transactions",
    ),
]