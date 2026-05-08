from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('profiles', '0002_post_price'),
    ]

    operations = [
        migrations.RunSQL(
            """
            ALTER TABLE profiles_customuser
            ALTER COLUMN wallet_address DROP NOT NULL;
            """,
            reverse_sql="""
            ALTER TABLE profiles_customuser
            ALTER COLUMN wallet_address SET NOT NULL;
            """
        ),
    ]