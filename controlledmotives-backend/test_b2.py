import os
from dotenv import load_dotenv
load_dotenv()
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'controlledmotives.settings')
django.setup()

import stripe
from django.conf import settings
stripe.api_key = settings.STRIPE_SECRET_KEY

# Try creating a test connected account
try:
    acct = stripe.Account.create(
        type="custom",
        country="US",
        email="test@test.com",
        capabilities={"transfers": {"requested": True}},
        tos_acceptance={"service_agreement": "recipient"},
    )
    print(f"✓ Connect works: {acct.id}")
    stripe.Account.delete(acct.id)
except Exception as e:
    print(f"✗ Connect error: {e}")