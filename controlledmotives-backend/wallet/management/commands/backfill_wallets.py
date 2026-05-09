# wallet/management/commands/backfill_wallets.py

from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model

from wallet.models import (
    BlockchainWallet,
    WalletBalance,
)

from wallet.views import _create_wallet_for_user

User = get_user_model()


class Command(BaseCommand):
    help = "Create custodial wallets for existing users missing wallets"

    def handle(self, *args, **options):

        created_wallets = 0
        created_balances = 0

        users = User.objects.all()

        for user in users:

            # ----------------------------------------------------------- #
            # Create wallet if missing                                    #
            # ----------------------------------------------------------- #

            if not BlockchainWallet.objects.filter(user=user).exists():

                try:
                    _create_wallet_for_user(user)

                    created_wallets += 1

                    self.stdout.write(
                        self.style.SUCCESS(
                            f"Created wallet for {user.username}"
                        )
                    )

                except Exception as e:

                    self.stdout.write(
                        self.style.ERROR(
                            f"Failed wallet for {user.username}: {e}"
                        )
                    )

                    continue

            # ----------------------------------------------------------- #
            # Ensure balance exists                                       #
            # ----------------------------------------------------------- #

            _, created = WalletBalance.objects.get_or_create(
                user=user,
                defaults={"balance_wei": "0"},
            )

            if created:
                created_balances += 1

        self.stdout.write("")

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. Created {created_wallets} wallets "
                f"and {created_balances} balances."
            )
        )