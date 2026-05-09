"""
wallet/serializers.py
"""
from rest_framework import serializers
from .models import BlockchainWallet, WalletBalance, WalletTransaction


class WalletSerializer(serializers.ModelSerializer):
    balance_eth = serializers.SerializerMethodField()
    balance_wei = serializers.SerializerMethodField()

    class Meta:
        model = BlockchainWallet
        fields = ["address", "created_at", "balance_eth", "balance_wei"]
        # encrypted_private_key is intentionally excluded

    def get_balance_eth(self, obj):
        try:
            return round(obj.user.wallet_balance.balance_eth, 8)
        except Exception:
            return 0.0

    def get_balance_wei(self, obj):
        try:
            return obj.user.wallet_balance.balance_wei
        except Exception:
            return "0"


class WalletTransactionSerializer(serializers.ModelSerializer):
    from_username = serializers.CharField(source="from_user.username", default=None)
    to_username   = serializers.CharField(source="to_user.username",   default=None)
    amount_eth    = serializers.SerializerMethodField()
    direction     = serializers.SerializerMethodField()

    class Meta:
        model = WalletTransaction
        fields = [
            "id",
            "tx_type",
            "status",
            "from_username",
            "to_username",
            "to_address",
            "amount_eth",
            "amount_wei",
            "tx_hash",
            "note",
            "direction",
            "created_at",
        ]

    def get_amount_eth(self, obj):
        return round(obj.amount_eth, 8)

    def get_direction(self, obj):
        """'sent' or 'received' from the requesting user's perspective."""
        request = self.context.get("request")
        if not request:
            return None
        if obj.from_user == request.user:
            return "sent"
        return "received"