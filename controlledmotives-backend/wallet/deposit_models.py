# ─────────────────────────────────────────────────────────────────────────
# wallet/deposit_models.py — add these fields to the existing DepositOrder
# class. All are blank/nullable with safe defaults so this is a pure
# additive migration — nothing about the existing Binance flow changes.
# ─────────────────────────────────────────────────────────────────────────

from django.db import models
from django.conf import settings
from decimal import Decimal


class DepositOrder(models.Model):

    class Status(models.TextChoices):
        PENDING  = "PENDING",  "Pending"
        PAID     = "PAID",     "Paid"
        EXPIRED  = "EXPIRED",  "Expired"
        FAILED   = "FAILED",   "Failed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="deposit_orders",
    )
    merchant_trade_no = models.CharField(max_length=64, unique=True)
    prepay_id         = models.CharField(max_length=64, blank=True)
    amount_usd        = models.DecimalField(max_digits=12, decimal_places=2)
    status            = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    credited          = models.BooleanField(default=False)
    created_at        = models.DateTimeField(auto_now_add=True)
    updated_at        = models.DateTimeField(auto_now=True)

    # ── New fields for Paynow (and to generally distinguish the rail) ──────
    method       = models.CharField(max_length=10, default="binance")   # "binance" | "paynow"
    submethod    = models.CharField(max_length=20, blank=True, default="")  # ecocash/onemoney/telecash/card
    phone        = models.CharField(max_length=20, blank=True, default="")
    poll_url     = models.URLField(blank=True, default="")   # Paynow: where we check status
    redirect_url = models.URLField(blank=True, default="")   # Paynow card: hosted payment page
    expire_time  = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} — ${self.amount_usd} [{self.status}]"