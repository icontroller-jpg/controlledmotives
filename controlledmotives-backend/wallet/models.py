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
from auditlog.registry import auditlog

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



class StripeConnectAccount(models.Model):
    """
    One Stripe Custom connected account per user.
    Created lazily on first payout setup.
    """
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="stripe_connect",
    )
    stripe_account_id = models.CharField(
        max_length=64,
        unique=True,
        help_text="acct_... Stripe Connect account ID",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "wallet_stripe_connect_account"

    def __str__(self):
        return f"{self.user.username} — {self.stripe_account_id}"


class PayoutCard(models.Model):
    """
    A debit card attached to a user's Stripe Connect account
    as an external account for payouts.
    No raw PAN is stored — only Stripe's external account ID + display fields.
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="payout_cards",
    )
    stripe_external_account_id = models.CharField(
        max_length=64,
        help_text="card_... Stripe external account ID",
    )
    # Safe display fields (no raw PAN)
    brand            = models.CharField(max_length=20, blank=True)   # visa / mastercard
    last4            = models.CharField(max_length=4,  blank=True)
    exp_month        = models.PositiveSmallIntegerField(null=True, blank=True)
    exp_year         = models.PositiveSmallIntegerField(null=True, blank=True)
    is_default       = models.BooleanField(default=False)
    supports_instant = models.BooleanField(
        default=False,
        help_text="True if Stripe confirms this card is instant-payout eligible",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table  = "wallet_payout_card"
        ordering  = ["-is_default", "-created_at"]

    def __str__(self):
        return f"{self.user.username} — {self.brand} ••••{self.last4}"


class PayoutTransaction(models.Model):
    """
    Audit record for every cash-out request.
    """
    class Method(models.TextChoices):
        INSTANT  = "instant",  "Instant (minutes)"
        STANDARD = "standard", "Standard (1–2 days)"

    class Status(models.TextChoices):
        PENDING   = "pending",   "Pending"
        PAID      = "paid",      "Paid"
        FAILED    = "failed",    "Failed"
        CANCELLED = "cancelled", "Cancelled"

    class SourceAsset(models.TextChoices):
        USD = "USD", "USD balance"
        ETH = "ETH", "ETH (auto-converted)"

    user             = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="payout_transactions",
    )
    payout_card      = models.ForeignKey(
        PayoutCard,
        on_delete=models.SET_NULL,
        null=True,
        related_name="payouts",
    )
    source_asset     = models.CharField(max_length=4,  choices=SourceAsset.choices, default=SourceAsset.USD)
    amount_usd       = models.DecimalField(max_digits=12, decimal_places=2)
    fee_usd          = models.DecimalField(max_digits=8,  decimal_places=2, default=0)
    net_usd          = models.DecimalField(max_digits=12, decimal_places=2)
    method           = models.CharField(max_length=10, choices=Method.choices)
    status           = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    stripe_payout_id = models.CharField(max_length=64, blank=True)
    failure_message  = models.TextField(blank=True)
    created_at       = models.DateTimeField(auto_now_add=True)
    updated_at       = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "wallet_payout_transaction"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} — ${self.amount_usd} {self.method} [{self.status}]"


# --------------------------------------------------------------------------- #
#  RazorpayX bank/UPI payout — second withdrawal rail alongside PayoutCard.    #
#  RazorpayX has no "card payout" concept, only fund accounts of type         #
#  bank_account or vpa, so this mirrors PayoutCard/PayoutTransaction's shape  #
#  with fields for those instead.                                             #
# --------------------------------------------------------------------------- #

class PayoutBankAccount(models.Model):
    """
    A bank account or UPI ID registered as a RazorpayX fund account for
    payouts. No full account number is stored — only Razorpay's fund
    account ID + display fields (last 4 digits / VPA).
    """
    class AccountType(models.TextChoices):
        BANK = "bank", "Bank account"
        UPI  = "upi",  "UPI"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="payout_bank_accounts",
    )
    account_type = models.CharField(max_length=10, choices=AccountType.choices)

    # Bank sub-type display fields (blank for UPI)
    account_holder_name  = models.CharField(max_length=120, blank=True)
    account_number_last4 = models.CharField(max_length=4,  blank=True)
    ifsc                 = models.CharField(max_length=11, blank=True)

    # UPI sub-type display field (blank for bank)
    vpa = models.CharField(max_length=120, blank=True)

    razorpay_contact_id      = models.CharField(max_length=64, blank=True)
    razorpay_fund_account_id = models.CharField(max_length=64, blank=True)

    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "wallet_payout_bank_account"
        ordering = ["-is_default", "-created_at"]

    def __str__(self):
        label = self.vpa if self.account_type == self.AccountType.UPI else f"••••{self.account_number_last4}"
        return f"{self.user.username} — {label}"


class RazorpayXPayout(models.Model):
    """
    Audit record for every RazorpayX bank/UPI payout request — the
    bank/UPI counterpart to PayoutTransaction.
    """
    class Mode(models.TextChoices):
        IMPS = "IMPS", "IMPS (instant)"
        NEFT = "NEFT", "NEFT (standard)"
        UPI  = "UPI",  "UPI (instant)"

    class Status(models.TextChoices):
        PENDING    = "pending",    "Pending"
        PROCESSING = "processing", "Processing"
        PROCESSED  = "processed",  "Processed"
        FAILED     = "failed",     "Failed"
        REVERSED   = "reversed",   "Reversed"

    user         = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="razorpayx_payouts",
    )
    bank_account = models.ForeignKey(
        PayoutBankAccount,
        on_delete=models.PROTECT,
        related_name="payouts",
    )

    amount_usd = models.DecimalField(max_digits=12, decimal_places=2)
    amount_inr = models.DecimalField(max_digits=12, decimal_places=2)
    mode       = models.CharField(max_length=10, choices=Mode.choices)

    razorpayx_payout_id = models.CharField(max_length=64, blank=True, db_index=True)
    idempotency_key     = models.CharField(max_length=64, unique=True)

    status             = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    failure_reason      = models.TextField(blank=True)
    reversed_to_wallet  = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "wallet_razorpayx_payout"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} — ${self.amount_usd} {self.mode} [{self.status}]"


from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db import transaction as db_transaction

from .models import AssetBalance, get_or_create_balance  # already exists

# --------------------------------------------------------------------------- #
#  Constants                                                                   #
# --------------------------------------------------------------------------- #

PLATFORM_FEE_PERCENT = Decimal("1.9")
TREASURY_USERNAME = "TREASURY"  # dedicated internal user


# --------------------------------------------------------------------------- #
#  ArtSale                                                                     #
# --------------------------------------------------------------------------- #

class ArtSale(models.Model):
    """
    Immutable record of every artwork purchase settled internally.

    All monetary fields use Decimal with 18 d.p. (same as AssetBalance).
    """

    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="art_purchases",
    )
    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="art_sales",
    )
    # FK to your existing Post model (artwork listing)
    post = models.ForeignKey(
        "profiles.Post",  # ← replace "yourapp" with your actual app label
        on_delete=models.PROTECT,
        related_name="sales",
    )

    asset = models.CharField(max_length=10)  # e.g. "ETH", "USD"

    gross_amount = models.DecimalField(max_digits=30, decimal_places=18)
    platform_fee = models.DecimalField(max_digits=30, decimal_places=18)
    seller_amount = models.DecimalField(max_digits=30, decimal_places=18)

    fee_percent = models.DecimalField(
        max_digits=6, decimal_places=4,
        default=PLATFORM_FEE_PERCENT,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "wallet_art_sale"
        ordering = ["-created_at"]
        verbose_name = "Art sale"
        verbose_name_plural = "Art sales"

    def __str__(self):
        return (
            f"ArtSale #{self.pk} | "
            f"{self.buyer.username} → {self.seller.username} | "
            f"{self.gross_amount} {self.asset}"
        )


# --------------------------------------------------------------------------- #
#  Treasury helper                                                             #
# --------------------------------------------------------------------------- #

def get_treasury_user():
    """
    Return (or lazily create) the dedicated TREASURY platform user.
    This user never logs in — it just holds platform-profit balances
    inside AssetBalance rows, the same as any other user.
    """
    from django.contrib.auth import get_user_model
    User = get_user_model()

    user, created = User.objects.get_or_create(
        username=TREASURY_USERNAME,
        defaults={
            "email": "treasury@internal.platform",
            "is_active": False,  # cannot log in
        },
    )
    return user


def credit_treasury(asset: str, amount: Decimal) -> None:
    """
    Add `amount` of `asset` to the TREASURY's AssetBalance.
    Must be called *inside* an atomic block that already holds the
    select_for_update() lock on the treasury row (see settle_art_sale).
    """
    treasury = get_treasury_user()
    treasury_bal = (
        AssetBalance.objects
        .select_for_update()
        .get_or_create(user=treasury, asset=asset)[0]
    )
    treasury_bal.credit(amount)

# --------------------------------------------------------------------------- #
#  Binance treasury bridge — Paynow (Zimbabwe, USD/ZWL) → Binance Convert     #
#  (fiat-pegged balance → USDT) → USDT withdrawn on-chain to the Indian       #
#  exchange / liquidity partner → later wired into RazorpayX (India, INR).   #
#                                                                              #
#  Staff-initiated, API-executed: staff triggers each leg from the treasury   #
#  dashboard, this app calls Binance's real Convert/Withdraw endpoints, and   #
#  the response is recorded here for audit + reconciliation against          #
#  PlatformTreasury's running USDT balance.                                  #
# --------------------------------------------------------------------------- #

class BinanceTreasuryConversion(models.Model):
    """
    Audit record for every Binance treasury operation:
        BUY      — fiat-pegged asset converted to USDT (Convert API)
        WITHDRAW — USDT sent on-chain to the Indian exchange / liquidity
                   partner's deposit address (Withdraw API)
    """
    class Direction(models.TextChoices):
        BUY      = "buy",      "Buy (fiat asset → USDT via Convert)"
        WITHDRAW = "withdraw", "Withdraw (USDT → on-chain to liquidity partner)"

    class Status(models.TextChoices):
        PENDING   = "pending",   "Pending (awaiting confirmation)"
        CONFIRMED = "confirmed", "Confirmed"
        FAILED    = "failed",    "Failed"

    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="binance_treasury_conversions",
        help_text="Staff member who initiated this treasury operation.",
    )
    direction = models.CharField(max_length=10, choices=Direction.choices)

    # For BUY: fiat-pegged amount converted. For WITHDRAW: USDT amount sent.
    source_amount   = models.DecimalField(max_digits=20, decimal_places=6)
    source_currency = models.CharField(max_length=10)  # e.g. "USD" (buy) or "USDT" (withdraw)

    # For BUY: USDT amount received back from Convert. For WITHDRAW: null
    # (the destination amount is the recipient exchange's problem, not ours —
    # we only know what left our Binance account, minus network fee).
    settled_amount   = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    settled_currency = models.CharField(max_length=10, blank=True)

    # WITHDRAW-only: destination on-chain details
    network             = models.CharField(max_length=20, blank=True)  # e.g. "TRX", "BSC"
    destination_address = models.CharField(max_length=128, blank=True)
    tx_hash              = models.CharField(max_length=128, blank=True)

    binance_quote_id    = models.CharField(max_length=64, blank=True, db_index=True)  # BUY
    binance_order_id    = models.CharField(max_length=64, blank=True, db_index=True)  # BUY
    binance_withdraw_id = models.CharField(max_length=64, blank=True, db_index=True)  # WITHDRAW

    status         = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    failure_reason = models.TextField(blank=True)
    notes          = models.TextField(blank=True, help_text="e.g. which Paynow settlement batch this corresponds to.")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "wallet_binance_treasury_conversion"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.direction} {self.source_amount} {self.source_currency} [{self.status}]"


auditlog.register(AssetBalance)
auditlog.register(PayoutTransaction)
auditlog.register(RazorpayXPayout)
auditlog.register(BinanceTreasuryConversion)
auditlog.register(PlatformTreasury)