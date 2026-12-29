
from django.db import migrations


def make_wallet_nullable(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute("""
            ALTER TABLE profiles_customuser
            ALTER COLUMN wallet_address DROP NOT NULL;
        """)


def restore_wallet_not_null(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute("""
            ALTER TABLE profiles_customuser
            ALTER COLUMN wallet_address SET NOT NULL;
        """)


class Migration(migrations.Migration):

    dependencies = [
        ('profiles', '0002_post_price'),
    ]

    operations = [
        migrations.RunPython(
            make_wallet_nullable,
            reverse_code=restore_wallet_not_null,
        ),
    ]
