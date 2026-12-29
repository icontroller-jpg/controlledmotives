import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("desk", "0006_catalogue"),
    ]

    operations = [
        migrations.CreateModel(
            name="CatalogueExclusion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("artwork_id", models.PositiveIntegerField(unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("hidden_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="desk.member")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.DeleteModel(name="CatalogueListing"),
    ]