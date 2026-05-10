from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model

from wallet.models import BlockchainWallet, WalletBalance
from wallet.views import _create_wallet_for_user

User = get_user_model()


class Command(BaseCommand):
    help = "Backfill wallets for all users and sync wallet_address"

    def handle(self, *args, **kwargs):

        users = User.objects.all()
        created = 0
        updated = 0

        for user in users:

            # 1. Ensure wallet exists
            wallet = BlockchainWallet.objects.filter(user=user).first()

            if not wallet:
                try:
                    wallet = _create_wallet_for_user(user)
                    created += 1
                    self.stdout.write(f"Created wallet for {user.username}")
                except Exception as e:
                    self.stdout.write(f"Failed wallet for {user.username}: {e}")
                    continue

            # 2. Ensure balance exists
            WalletBalance.objects.get_or_create(user=user)

            # 3. Sync into CustomUser if field exists
            if hasattr(user, "wallet_address"):
                if user.wallet_address != wallet.address:
                    user.wallet_address = wallet.address
                    user.save(update_fields=["wallet_address"])
                    updated += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. Created wallets: {created}, updated users: {updated}"
            )
        )