"""
wallet/urls.py
--------------
Mount in your main urls.py:
    path("api/wallet/", include("wallet.urls")),
"""
from django.urls import path
from . import views
from .payout_views import (
     payout_setup_intent,
     payout_attach_card,
     payout_cards_list,
     payout_card_delete,
     payout_withdraw,

 )
from .razorpayx_views import (
    payout_bank_accounts_list,
    payout_bank_account_add,
    payout_bank_account_delete,
    razorpayx_withdraw,
    razorpayx_webhook,
)
from .binance_treasury_views import (
    treasury_dashboard,
    binance_convert_quote,
    binance_convert_confirm,
    binance_withdraw_usdt,
    binance_check_status,
)
from .views import request_withdrawal_otp, buy_artwork
from .deposit_views import deposit_create, deposit_status, deposit_webhook, paynow_webhook

urlpatterns = [
    path("",          views.wallet_info,            name="wallet-info"),
    path("balance/",  views.wallet_balance_onchain,  name="wallet-balance-onchain"),
    path("transfer/", views.wallet_transfer,          name="wallet-transfer"),
    path("send/",     views.wallet_send_onchain,      name="wallet-send-onchain"),
    path("history/",  views.wallet_history,           name="wallet-history"),

    # ── Card payout (Stripe) ──
    path("payout/setup-intent/",  payout_setup_intent, name="payout-setup-intent"),
    path("payout/attach-card/",   payout_attach_card,  name="payout-attach-card"),
    path("payout/cards/",         payout_cards_list,   name="payout-cards"),
    path("payout/cards/<int:card_id>/", payout_card_delete, name="payout-card-delete"),
    path("payout/withdraw/",      payout_withdraw,     name="payout-withdraw"),

    # ── Bank/UPI payout (RazorpayX) — added ──
    path("payout/bank-accounts/",                  payout_bank_accounts_list,  name="payout-bank-accounts"),
    path("payout/bank-accounts/add/",              payout_bank_account_add,   name="payout-bank-account-add"),
    path("payout/bank-accounts/<int:account_id>/", payout_bank_account_delete, name="payout-bank-account-delete"),
    path("payout/razorpayx/withdraw/",             razorpayx_withdraw,        name="razorpayx-withdraw"),
    path("payout/razorpayx/webhook/",              razorpayx_webhook,         name="razorpayx-webhook"),

    # ── Treasury bridge: Paynow → Binance Convert/Withdraw → RazorpayX (staff-only) ──
    path("treasury/dashboard/", treasury_dashboard, name="treasury-dashboard"),
    path("treasury/binance/convert/quote/", binance_convert_quote, name="binance-convert-quote"),
    path("treasury/binance/convert/confirm/", binance_convert_confirm, name="binance-convert-confirm"),
    path("treasury/binance/withdraw/", binance_withdraw_usdt, name="binance-withdraw"),
    path("treasury/binance/status/<int:conversion_id>/", binance_check_status, name="binance-check-status"),
    path("otp/request/", request_withdrawal_otp, name="withdrawal-otp"),

    # NOTE (pre-existing, not touched): this path is registered under this
    # file, which your main urls.py mounts at "api/wallet/" — so as written
    # buy_artwork actually resolves at /api/wallet/api/art/buy/, not
    # /api/art/buy/. Flagging since api.js's buyArtwork() posts to
    # /api/art/buy/ directly and would 404 against this. Unrelated to the
    # Razorpay payout wiring, so left as-is.
    path("api/art/buy/", buy_artwork, name="buy_artwork"),

    path("deposit/create/",  deposit_create,  name="deposit-create"),
    path("deposit/status/",  deposit_status,  name="deposit-status"),
    path("deposit/webhook/", deposit_webhook, name="deposit-webhook"),
    path(
        "deposit/paynow/webhook/",
        paynow_webhook,
        name="paynow_webhook",
    ),
    path(
        "quote/",
        views.get_swap_quote,
        name="wallet_quote",
    ),

    path(
        "swap/",
        views.execute_swap,
        name="wallet_swap",
    ),
    path("transactions/", views.wallet_history, name="wallet-transactions"),
]