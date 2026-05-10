"""
wallet/models.py
----------------
Models for the custodial wallet system.

BlockchainWallet  — one wallet per user, private key AES-256 encrypted
WalletBalance     — internal ledger balance (fast, no RPC needed)
WalletTransaction — full audit trail: internal transfers + on-chain sends
"""

from django.db import models
from django.conf import settings
from django.utils import timezone
from django.db import transaction as db_transaction
from decimal import Decimal

# --------------------------------------------------------------------------- #
#  BlockchainWallet                                                            #
# --------------------------------------------------------------------------- #

class BlockchainWallet(models.Model):
    """
    One Ethereum wallet per user.
    Private key is ALWAYS stored encrypted via wallet.crypto.encrypt_key().
    The raw private_key field from the old profiles app is intentionally
    absent here — never store plaintext keys.
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="custodial_wallet",
    )
    address = models.CharField(
        max_length=42,
        unique=True,
        help_text="0x-prefixed Ethereum address (checksummed)",
    )
    encrypted_private_key = models.TextField(
        help_text="AES-256-GCM encrypted private key, base64-encoded. Never expose raw.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "wallet_blockchain_wallet"
        verbose_name = "Blockchain wallet"
        verbose_name_plural = "Blockchain wallets"

    def __str__(self):
        return f"{self.user.username} — {self.address}"

    # ---------------------------------------------------------------------- #
    #  Key access (always decrypt in memory, never persist plaintext)         #
    # ---------------------------------------------------------------------- #

    def get_private_key(self) -> str:
        """
        Decrypt and return the private key for signing.
        Use inside a try/finally — never assign the return value to a
        persistent variable or log it.
        """
        from wallet.crypto import decrypt_key
        return decrypt_key(self.encrypted_private_key)


# --------------------------------------------------------------------------- #
#  WalletBalance                                                               #
# --------------------------------------------------------------------------- #

class WalletBalance(models.Model):
    """
    Internal ledger balance for each user.
    This is the source of truth for instant internal transfers.
    On-chain balance is fetched live via RPC and shown separately.
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wallet_balance",
    )
    # Store as string to avoid float precision issues
    balance_wei = models.CharField(
        max_length=40,
        default="0",
        help_text="Balance in wei (1 ETH = 10^18 wei). Use int() to read.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "wallet_balance"
        verbose_name = "Wallet balance"
        verbose_name_plural = "Wallet balances"

    def __str__(self):
        eth = int(self.balance_wei) / 10**18
        return f"{self.user.username} — {eth:.6f} ETH"

    @property
    def balance_eth(self) -> float:
        return int(self.balance_wei) / 10**18

    def credit(self, amount_wei: int):
        """Add funds. Call inside a select_for_update() block."""
        self.balance_wei = str(int(self.balance_wei) + amount_wei)
        self.save(update_fields=["balance_wei", "updated_at"])

    def debit(self, amount_wei: int):
        """Remove funds. Raises ValueError if insufficient balance."""
        current = int(self.balance_wei)
        if amount_wei > current:
            raise ValueError(
                f"Insufficient balance: have {current} wei, need {amount_wei} wei"
            )
        self.balance_wei = str(current - amount_wei)
        self.save(update_fields=["balance_wei", "updated_at"])


# --------------------------------------------------------------------------- #
#  WalletTransaction                                                           #
# --------------------------------------------------------------------------- #

class WalletTransaction(models.Model):
    """
    Full audit trail for every wallet event.
    Types:
        internal   — user-to-user transfer (DB only, instant)
        withdraw   — on-chain send (requires signing)
        deposit    — on-chain receive (detected via webhook/polling)
    """

    class TxType(models.TextChoices):
        INTERNAL = "internal", "Internal transfer"
        WITHDRAW = "withdraw",  "On-chain withdrawal"
        DEPOSIT  = "deposit",   "On-chain deposit"

    class TxStatus(models.TextChoices):
        PENDING   = "pending",   "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        FAILED    = "failed",    "Failed"

    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="wallet_sends",
    )
    to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="wallet_receives",
    )
    # For on-chain sends/receives: the external address
    to_address = models.CharField(max_length=42, blank=True)

    amount_wei = models.CharField(
        max_length=40,
        help_text="Transfer amount in wei",
    )
    tx_type  = models.CharField(max_length=10, choices=TxType.choices)
    status   = models.CharField(
        max_length=10,
        choices=TxStatus.choices,
        default=TxStatus.PENDING,
    )
    tx_hash  = models.CharField(
        max_length=66,
        blank=True,
        help_text="On-chain transaction hash (0x...)",
    )
    note     = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "wallet_transaction"
        ordering = ["-created_at"]
        verbose_name = "Wallet transaction"
        verbose_name_plural = "Wallet transactions"

    def __str__(self):
        amt = int(self.amount_wei) / 10**18
        return f"[{self.tx_type}] {self.from_user} → {self.to_user or self.to_address} {amt:.6f} ETH"

    @property
    def amount_eth(self) -> float:
        return int(self.amount_wei) / 10**18


# --------------------------------------------------------------------------- #
#  Atomic internal transfer helper                                             #
# --------------------------------------------------------------------------- #

def transfer_internal(
    from_user,
    to_user,
    amount_wei: int,
    note: str = "",
) -> "WalletTransaction":
    """
    Atomically move funds between two internal balances.
    Raises ValueError on insufficient funds.
    Returns the WalletTransaction record.

    Usage:
        tx = transfer_internal(request.user, recipient, amount_wei=50000000000000000)
    """
    if amount_wei <= 0:
        raise ValueError("Transfer amount must be positive.")
    if from_user == to_user:
        raise ValueError("Cannot transfer to yourself.")

    with db_transaction.atomic():
        # Lock both rows to prevent race conditions
        sender_bal = (
            WalletBalance.objects
            .select_for_update()
            .get_or_create(user=from_user)[0]
        )
        receiver_bal = (
            WalletBalance.objects
            .select_for_update()
            .get_or_create(user=to_user)[0]
        )

        sender_bal.debit(amount_wei)       # raises ValueError if broke
        receiver_bal.credit(amount_wei)

        tx = WalletTransaction.objects.create(
            from_user=from_user,
            to_user=to_user,
            amount_wei=str(amount_wei),
            tx_type=WalletTransaction.TxType.INTERNAL,
            status=WalletTransaction.TxStatus.CONFIRMED,  # instant
            note=note,
        )

    return tx





from django.utils import timezone
from datetime import timedelta
import random


class WithdrawalOTP(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="withdrawal_otps",
    )

    code = models.CharField(max_length=6)

    created_at = models.DateTimeField(auto_now_add=True)

    expires_at = models.DateTimeField()

    used = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def is_valid(self):
        return (
            not self.used and
            timezone.now() < self.expires_at
        )

    @staticmethod
    def generate_code():
        return f"{random.randint(100000, 999999)}"


class AssetBalance(models.Model):
    """
    Multi-asset internal balance ledger.

    Examples:
        ETH
        USDT
        BTC
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="asset_balances",
    )

    asset = models.CharField(
        max_length=10,
    )

    balance = models.DecimalField(
        max_digits=30,
        decimal_places=18,
        default=0,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        unique_together = ("user", "asset")

    def __str__(self):
        return f"{self.user.username} {self.asset} {self.balance}"

    # ------------------------------------------------------------ #
    # Balance helpers
    # ------------------------------------------------------------ #

    def credit(self, amount):

        amount = Decimal(amount)

        self.balance += amount

        self.save(
            update_fields=[
                "balance",
                "updated_at",
            ]
        )

    def debit(self, amount):

        amount = Decimal(amount)

        if self.balance < amount:
            raise ValueError(
                f"Insufficient {self.asset} balance."
            )

        self.balance -= amount

        self.save(
            update_fields=[
                "balance",
                "updated_at",
            ]
        )

def get_or_create_balance(user, asset):
    balance, _ = AssetBalance.objects.get_or_create(
        user=user,
        asset=asset,
    )

    return balance


class PlatformTreasury(models.Model):

    asset = models.CharField(
        max_length=10,
        unique=True,
    )

    balance = models.DecimalField(
        max_digits=30,
        decimal_places=18,
        default=0,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )


class SwapTransaction(models.Model):

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="swap_transactions",
    )

    from_asset = models.CharField(
        max_length=10,
    )

    to_asset = models.CharField(
        max_length=10,
    )

    amount_in = models.DecimalField(
        max_digits=30,
        decimal_places=18,
    )

    amount_out = models.DecimalField(
        max_digits=30,
        decimal_places=18,
    )

    market_price = models.DecimalField(
        max_digits=30,
        decimal_places=8,
    )

    executed_price = models.DecimalField(
        max_digits=30,
        decimal_places=8,
    )

    spread_percent = models.DecimalField(
        max_digits=10,
        decimal_places=4,
    )

    spread_profit = models.DecimalField(
        max_digits=30,
        decimal_places=18,
        default=0,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"{self.user.username} "
            f"{self.from_asset}->{self.to_asset}"
        )