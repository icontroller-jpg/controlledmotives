from django.contrib import admin
from .models import (
    BlockchainWallet,
    WalletBalance,
    WalletTransaction,
    WithdrawalOTP,
    AssetBalance,
    PlatformTreasury,
    SwapTransaction,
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