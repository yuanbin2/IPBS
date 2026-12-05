from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("agent_api", "0059_tool_gateway"),
    ]

    operations = [
        migrations.CreateModel(
            name="LongTask",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("workspace_key", models.CharField(db_index=True, default="default-workspace", max_length=80)),
                ("task_type", models.CharField(max_length=60)),
                ("payload", models.JSONField(default=dict)),
                ("status", models.CharField(choices=[("queued", "Queued"), ("running", "Running"), ("succeeded", "Succeeded"), ("failed", "Failed"), ("cancelled", "Cancelled")], default="queued", max_length=12)),
                ("idempotency_key", models.CharField(max_length=64, unique=True)),
                ("worker_id", models.CharField(blank=True, default="", max_length=80)),
                ("lease_expires_at", models.DateTimeField(blank=True, null=True)),
                ("lease_epoch", models.PositiveIntegerField(default=0)),
                ("attempts", models.PositiveIntegerField(default=0)),
                ("max_attempts", models.PositiveIntegerField(default=3)),
                ("cancel_requested", models.BooleanField(default=False)),
                ("result", models.JSONField(blank=True, default=None, null=True)),
                ("error", models.CharField(blank=True, default="", max_length=200)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddIndex(
            model_name="longtask",
            index=models.Index(fields=["status", "lease_expires_at"], name="longtask_lease_idx"),
        ),
    ]
