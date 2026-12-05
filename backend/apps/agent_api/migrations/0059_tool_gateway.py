from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("agent_api", "0058_prompt_artifact"),
    ]

    operations = [
        migrations.CreateModel(
            name="ToolApproval",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tool_name", models.CharField(max_length=80)),
                ("params_fingerprint", models.CharField(max_length=64)),
                ("approved_by", models.CharField(blank=True, default="", max_length=80)),
                ("approved_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("expires_at", models.DateTimeField()),
            ],
            options={"ordering": ["-approved_at"]},
        ),
        migrations.CreateModel(
            name="ToolInvocation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tool_name", models.CharField(max_length=80)),
                ("params_fingerprint", models.CharField(max_length=64, db_index=True)),
                ("request_id", models.CharField(db_index=True, max_length=64)),
                ("status", models.CharField(choices=[("running", "Running"), ("success", "Success"), ("failed", "Failed")], default="running", max_length=12)),
                ("result_digest", models.CharField(blank=True, default="", max_length=64)),
                ("error_code", models.CharField(blank=True, default="", max_length=80)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddConstraint(
            model_name="toolinvocation",
            constraint=models.UniqueConstraint(fields=("request_id",), name="unique_tool_invocation_request"),
        ),
        migrations.AddIndex(
            model_name="toolapproval",
            index=models.Index(fields=["tool_name", "params_fingerprint"], name="tool_approval_fp_idx"),
        ),
    ]
