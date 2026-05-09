# wallet/admin.py

from django.contrib import admin
from .models import (
    BlockchainWallet,
    WalletBalance,
    WalletTransaction,
)


# -------------------------------------------------------------------
# Blockchain Wallet
# -------------------------------------------------------------------

@admin.register(BlockchainWallet)
class BlockchainWalletAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "address",
        "created_at",
    )

    search_fields = (
        "user__username",
        "user__email",
        "address",
    )

    readonly_fields = (
        "user",
        "address",
        "created_at",
        "masked_private_key",
    )

    fieldsets = (
        ("Wallet Info", {
            "fields": (
                "user",
                "address",
                "created_at",
            )
        }),
        ("Security", {
            "fields": (
                "masked_private_key",
            ),
            "description": (
                "Private keys are encrypted with AES-256-GCM "
                "and are never shown in admin."
            )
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
    list_display = (
        "user",
        "balance_eth_display",
        "balance_wei",
        "updated_at",
    )

    search_fields = (
        "user__username",
        "user__email",
    )

    readonly_fields = (
        "user",
        "balance_wei",
        "balance_eth_display",
        "updated_at",
    )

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

    list_filter = (
        "tx_type",
        "status",
        "created_at",
    )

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

    fieldsets = (
        ("Transaction Info", {
            "fields": (
                "tx_type",
                "status",
                "amount_eth_display",
                "amount_wei",
            )
        }),

        ("Participants", {
            "fields": (
                "from_user",
                "to_user",
                "to_address",
            )
        }),

        ("Blockchain", {
            "fields": (
                "tx_hash",
            )
        }),

        ("Metadata", {
            "fields": (
                "note",
                "created_at",
                "updated_at",
            )
        }),
    )

    def amount_eth_display(self, obj):
        return f"{obj.amount_eth:.8f} ETH"

    amount_eth_display.short_description = "Amount"

    def short_tx_hash(self, obj):
        if not obj.tx_hash:
            return "-"
        return f"{obj.tx_hash[:10]}...{obj.tx_hash[-8:]}"

    short_tx_hash.short_description = "Tx Hash"

    def short_to_address(self, obj):
        if not obj.to_address:
            return "-"
        return f"{obj.to_address[:8]}...{obj.to_address[-6:]}"

    short_to_address.short_description = "External Address"

    def has_add_permission(self, request):
        return False