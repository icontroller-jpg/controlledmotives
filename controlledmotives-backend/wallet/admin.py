from django.contrib import admin
from .models import (
    BlockchainWallet,
    WalletBalance,
    WalletTransaction,
    WithdrawalOTP,
    AssetBalance,
    PlatformTreasury,
    SwapTransaction,
    LedgerEntry,
    IdempotencyKey,
    PurchaseAttemptLog,
)

# -------------------------------------------------------------------
# Blockchain Wallet
# -------------------------------------------------------------------

@admin.register(BlockchainWallet)
class BlockchainWalletAdmin(admin.ModelAdmin):
    list_display = ("user", "address", "created_at")
    search_fields = ("user__username", "user__email", "address")
    readonly_fields = ("user", "address", "created_at", "masked_private_key")

    fieldsets = (
        ("Wallet Info", {
            "fields": ("user", "address", "created_at")
        }),
        ("Security", {
            "fields": ("masked_private_key",),
            "description": "Private keys are AES-256 encrypted and never exposed."
        }),
    )

    def masked_private_key(self, obj):
        return "•••••••• ENCRYPTED ••••••••"

    masked_private_key.short_description = "Encrypted Private Key"

    def has_add_permission(self, request):
        return False


# -------------------------------------------------------------------
# Wallet Balance
# -------------------------------------------------------------------

@admin.register(WalletBalance)
class WalletBalanceAdmin(admin.ModelAdmin):
    list_display = ("user", "balance_eth_display", "balance_wei", "updated_at")
    search_fields = ("user__username", "user__email")
    readonly_fields = ("user", "balance_wei", "balance_eth_display", "updated_at")
    ordering = ("-updated_at",)

    def balance_eth_display(self, obj):
        return f"{obj.balance_eth:.8f} ETH"

    balance_eth_display.short_description = "Balance (ETH)"

    def has_add_permission(self, request):
        return False


# -------------------------------------------------------------------
# Wallet Transactions
# -------------------------------------------------------------------

@admin.register(WalletTransaction)
class WalletTransactionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "tx_type",
        "status",
        "from_user",
        "to_user",
        "short_to_address",
        "amount_eth_display",
        "short_tx_hash",
        "created_at",
    )

    list_filter = ("tx_type", "status", "created_at")
    search_fields = (
        "from_user__username",
        "to_user__username",
        "tx_hash",
        "to_address",
        "note",
    )

    readonly_fields = (
        "from_user",
        "to_user",
        "to_address",
        "amount_wei",
        "amount_eth_display",
        "tx_type",
        "status",
        "tx_hash",
        "note",
        "created_at",
        "updated_at",
    )

    ordering = ("-created_at",)

    def amount_eth_display(self, obj):
        return f"{obj.amount_eth:.8f} ETH"

    amount_eth_display.short_description = "Amount"

    def short_tx_hash(self, obj):
        if not obj.tx_hash:
            return "-"
        return f"{obj.tx_hash[:10]}...{obj.tx_hash[-8:]}"

    def short_to_address(self, obj):
        if not obj.to_address:
            return "-"
        return f"{obj.to_address[:8]}...{obj.to_address[-6:]}"

    def has_add_permission(self, request):
        return False


# -------------------------------------------------------------------
# Withdrawal OTP (Security-sensitive, read-only)
# -------------------------------------------------------------------

@admin.register(WithdrawalOTP)
class WithdrawalOTPAdmin(admin.ModelAdmin):
    list_display = ("user", "code", "used", "created_at", "expires_at")
    search_fields = ("user__username", "code")
    readonly_fields = ("user", "code", "created_at", "expires_at", "used")

    def has_add_permission(self, request):
        return False


# -------------------------------------------------------------------
# Asset Balances (multi-asset wallet)
# -------------------------------------------------------------------

@admin.register(AssetBalance)
class AssetBalanceAdmin(admin.ModelAdmin):
    list_display = ("user", "asset", "balance", "updated_at")
    search_fields = ("user__username", "asset")
    list_filter = ("asset",)
    readonly_fields = ("user", "asset", "balance", "updated_at")

    def has_add_permission(self, request):
        return False


# -------------------------------------------------------------------
# Platform Treasury (hot profit / spread pool)
# -------------------------------------------------------------------

@admin.register(PlatformTreasury)
class PlatformTreasuryAdmin(admin.ModelAdmin):
    list_display = ("asset", "balance", "updated_at")
    readonly_fields = ("asset", "balance", "updated_at")

    def has_add_permission(self, request):
        return False


# -------------------------------------------------------------------
# Swap Transactions (trading + spread engine)
# -------------------------------------------------------------------

@admin.register(SwapTransaction)
class SwapTransactionAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "from_asset",
        "to_asset",
        "amount_in",
        "amount_out",
        "market_price",
        "executed_price",
        "spread_percent",
        "spread_profit",
        "created_at",
    )

    list_filter = ("from_asset", "to_asset", "created_at")
    search_fields = ("user__username",)

    readonly_fields = (
        "user",
        "from_asset",
        "to_asset",
        "amount_in",
        "amount_out",
        "market_price",
        "executed_price",
        "spread_percent",
        "spread_profit",
        "created_at",
    )

    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False


# -------------------------------------------------------------------
# Ledger Entries — immutable audit trail. This is where every credit/
# debit this session built (wallet_transfer, buy_artwork, execute_swap)
# actually shows up. Read-only everywhere: no add, no edit, no delete —
# matches LedgerEntry.save()/.delete() raising on any attempted mutation,
# so the admin can't do what the model already refuses to let you do.
# -------------------------------------------------------------------

@admin.register(LedgerEntry)
class LedgerEntryAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "created_at",
        "user",
        "asset",
        "entry_type",
        "amount",
        "balance_after",
        "reason",
        "reference_type",
        "reference_id",
    )

    list_filter = ("entry_type", "reason", "asset", "created_at")
    search_fields = (
        "user__username",
        "user__email",
        "reference_type",
        "reference_id",
        "idempotency_key",
        "note",
    )

    readonly_fields = (
        "user",
        "asset",
        "entry_type",
        "amount",
        "balance_after",
        "reason",
        "reference_type",
        "reference_id",
        "idempotency_key",
        "note",
        "created_at",
    )

    ordering = ("-created_at",)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# -------------------------------------------------------------------
# Idempotency Keys — lets you see exactly which requests were deduped
# (status=completed and seen more than once means a client actually
# retried) vs which are mid-flight (in_progress) or failed and open to
# a fresh retry.
# -------------------------------------------------------------------

@admin.register(IdempotencyKey)
class IdempotencyKeyAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "created_at",
        "user",
        "endpoint",
        "key",
        "status",
        "response_status",
    )

    list_filter = ("endpoint", "status", "created_at")
    search_fields = ("user__username", "user__email", "key", "endpoint")

    readonly_fields = (
        "user",
        "endpoint",
        "key",
        "request_hash",
        "status",
        "response_status",
        "response_body",
        "created_at",
        "updated_at",
    )

    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PurchaseAttemptLog)
class PurchaseAttemptLogAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "created_at",
        "user",
        "content_type",
        "item_id",
        "amount_inr",
        "status",
        "razorpay_order_id",
    )

    list_filter = ("status", "content_type", "created_at")
    search_fields = (
        "user__username",
        "user__email",
        "item_id",
        "razorpay_order_id",
        "razorpay_payment_id",
        "failure_reason",
    )

    readonly_fields = (
        "user",
        "content_type",
        "item_id",
        "razorpay_order_id",
        "razorpay_payment_id",
        "amount_inr",
        "status",
        "failure_reason",
        "created_at",
        "updated_at",
    )

    ordering = ("-created_at",)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    # Unlike LedgerEntry, this one's allowed to be hand-corrected by staff
    # (e.g. annotating a failure_reason after investigating), so change
    # permission is left at the default rather than locked like the
    # ledger/idempotency admins.
    def has_delete_permission(self, request, obj=None):
        return False
