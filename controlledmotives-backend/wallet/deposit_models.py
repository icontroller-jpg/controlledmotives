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

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} — ${self.amount_usd} [{self.status}]"