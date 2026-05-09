"""
wallet/migrations/0001_initial.py
"""
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="BlockchainWallet",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ("address", models.CharField(max_length=42, unique=True, help_text="0x-prefixed Ethereum address (checksummed)")),
                ("encrypted_private_key", models.TextField(help_text="AES-256-GCM encrypted private key, base64-encoded. Never expose raw.")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("user", models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="custodial_wallet",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={"db_table": "wallet_blockchain_wallet", "verbose_name": "Blockchain wallet"},
        ),
        migrations.CreateModel(
            name="WalletBalance",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ("balance_wei", models.CharField(default="0", max_length=40, help_text="Balance in wei")),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="wallet_balance",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={"db_table": "wallet_balance", "verbose_name": "Wallet balance"},
        ),
        migrations.CreateModel(
            name="WalletTransaction",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ("to_address", models.CharField(blank=True, max_length=42)),
                ("amount_wei", models.CharField(max_length=40)),
                ("tx_type", models.CharField(
                    max_length=10,
                    choices=[("internal", "Internal transfer"), ("withdraw", "On-chain withdrawal"), ("deposit", "On-chain deposit")],
                )),
                ("status", models.CharField(
                    default="pending",
                    max_length=10,
                    choices=[("pending", "Pending"), ("confirmed", "Confirmed"), ("failed", "Failed")],
                )),
                ("tx_hash", models.CharField(blank=True, max_length=66)),
                ("note", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("from_user", models.ForeignKey(
                    null=True, blank=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="wallet_sends",
                    to=settings.AUTH_USER_MODEL,
                )),
                ("to_user", models.ForeignKey(
                    null=True, blank=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="wallet_receives",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={"db_table": "wallet_transaction", "ordering": ["-created_at"]},
        ),
    ]