# wallet/payout_views.py

import logging

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# PAYOUT SETUP
# ─────────────────────────────────────────────────────────────────────────────
#
# IMPORTANT:
# This endpoint previously attempted to create a Stripe Connect account.
#
# That does NOT work for your current Stripe platform configuration because
# Stripe is returning:
#
#   Connected accounts in IN cannot be created by platforms in AE.
#
# Indian bank accounts / UPI payouts should therefore use RazorpayX instead.
#
# The actual RazorpayX account setup is handled by:
#
#   POST /api/wallet/payout/bank-accounts/add/
#
# This endpoint is kept so an old frontend does not receive a 500 error.
# ─────────────────────────────────────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def payout_setup_intent(request):
    """
    Legacy compatibility endpoint.

    Stripe Connect is NOT used for Indian bank/UPI payout setup.

    The frontend should now use:

        POST /api/wallet/payout/bank-accounts/add/

    for:
        - Indian bank accounts
        - UPI IDs

    Expected bank body:

        {
            "account_type": "bank",
            "account_holder_name": "John Doe",
            "account_number": "123456789012",
            "ifsc": "HDFC0001234"
        }

    Expected UPI body:

        {
            "account_type": "upi",
            "vpa": "john@upi"
        }
    """

    log.info(
        "[payout_setup_intent] User %s requested legacy Stripe payout setup. "
        "Redirecting to RazorpayX payout setup.",
        request.user.id,
    )

    return Response(
        {
            "success": True,
            "provider": "razorpayx",
            "payout_type": "bank_or_upi",

            "message": (
                "Stripe Connect payout setup is not available for this account. "
                "Indian bank account and UPI payouts are handled through RazorpayX."
            ),

            "next_step": {
                "method": "POST",
                "endpoint": "/api/wallet/payout/bank-accounts/add/",
            },

            "supported_account_types": [
                "bank",
                "upi",
            ],

            "bank_fields": [
                "account_type",
                "account_holder_name",
                "account_number",
                "ifsc",
            ],

            "upi_fields": [
                "account_type",
                "vpa",
            ],
        },
        status=200,
    )