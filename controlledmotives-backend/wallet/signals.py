"""
wallet/signals.py
-----------------
Auto-generates a custodial wallet for every new user.
Fires on CustomUser post_save (created=True only).

Wire this up in wallet/apps.py — do NOT import directly in models.py.
"""

import logging

from django.db.models.signals import post_save
from django.dispatch import receiver
from django.conf import settings

logger = logging.getLogger(__name__)


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_wallet_for_new_user(sender, instance, created, **kwargs):
    """
    When a new user is created, automatically generate their custodial wallet.
    Silently skips if WALLET_ENCRYPTION_KEY is not configured (e.g. tests).
    """
    if not created:
        return

    import os
    if not os.environ.get("WALLET_ENCRYPTION_KEY"):
        logger.warning(
            "WALLET_ENCRYPTION_KEY not set — skipping wallet creation for user %s",
            instance.username,
        )
        return

    try:
        from wallet.models import BlockchainWallet
        if BlockchainWallet.objects.filter(user=instance).exists():
            return  # Already has a wallet (e.g. data migration)

        from wallet.views import _create_wallet_for_user
        wallet = _create_wallet_for_user(instance)
        logger.info(
            "Wallet created for user %s: %s",
            instance.username,
            wallet.address,
        )
    except Exception as e:
        # Never let wallet creation crash the signup flow
        logger.error(
            "Failed to create wallet for user %s: %s",
            instance.username,
            str(e),
            exc_info=True,
        )