from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("agent_api", "0055_document_source_version"),
    ]

    operations = [
        migrations.CreateModel(
            name="BudgetAccount",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("workspace_key", models.CharField(default="default-workspace", max_length=80, unique=True)),
                ("daily_token_limit", models.PositiveIntegerField(default=200000)),
                ("tokens_used_today", models.PositiveIntegerField(default=0)),
                ("day_stamp", models.DateField(default=django.utils.timezone.localdate)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name="BudgetReservation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("purpose", models.CharField(max_length=80)),
                ("model_name", models.CharField(blank=True, default="", max_length=80)),
                ("request_id", models.CharField(blank=True, db_index=True, default="", max_length=64)),
                ("estimated_tokens", models.PositiveIntegerField(default=0)),
                ("actual_tokens", models.PositiveIntegerField(blank=True, null=True)),
                ("status", models.CharField(choices=[("reserved", "Reserved"), ("settled", "Settled"), ("released", "Released")], default="reserved", max_length=16)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("settled_at", models.DateTimeField(blank=True, null=True)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reservations", to="agent_api.budgetaccount")),
            ],
        ),
    ]
