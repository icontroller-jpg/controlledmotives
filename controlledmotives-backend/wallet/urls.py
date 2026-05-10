"""
wallet/urls.py
--------------
Mount in your main urls.py:
    path("api/wallet/", include("wallet.urls")),
"""
from django.urls import path
from . import views

urlpatterns = [
    path("",          views.wallet_info,            name="wallet-info"),
    path("balance/",  views.wallet_balance_onchain,  name="wallet-balance-onchain"),
    path("transfer/", views.wallet_transfer,          name="wallet-transfer"),
    path("send/",     views.wallet_send_onchain,      name="wallet-send-onchain"),
    path("history/",  views.wallet_history,           name="wallet-history"),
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