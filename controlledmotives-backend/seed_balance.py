import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'controlledmotives.settings')  # ← change to your actual settings module
django.setup()

from django.contrib.auth import get_user_model
from wallet.models import get_or_create_balance

User = get_user_model()

user = User.objects.get(username='freesaint.jpg')
balance = get_or_create_balance(user, 'USD')
balance.credit(100)

print(f"✓ Credited $100 to {user.username}")
print(f"  New balance: ${balance.balance}")