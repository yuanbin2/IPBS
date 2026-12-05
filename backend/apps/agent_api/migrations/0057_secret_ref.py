from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("agent_api", "0056_budget_accounts"),
    ]

    operations = [
        migrations.CreateModel(
            name="SecretRef",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, unique=True)),
                ("provider", models.CharField(blank=True, default="", max_length=60)),
                ("description", models.CharField(blank=True, default="", max_length=200)),
                ("rotated_at", models.DateTimeField(blank=True, null=True)),
                ("last_verified_at", models.DateTimeField(blank=True, null=True)),
                ("last_verified_ok", models.BooleanField(default=False)),
                ("revoked", models.BooleanField(default=False)),
                ("revoked_reason", models.CharField(blank=True, default="", max_length=200)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["name"]},
        ),
    ]
