from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("agent_api", "0057_secret_ref"),
    ]

    operations = [
        migrations.CreateModel(
            name="PromptArtifact",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(db_index=True, max_length=80)),
                ("version", models.PositiveIntegerField(default=1)),
                ("body", models.TextField()),
                ("required_variables", models.JSONField(default=list)),
                ("source_digest", models.CharField(blank=True, default="", max_length=64)),
                ("notes", models.CharField(blank=True, default="", max_length=200)),
                ("status", models.CharField(choices=[("candidate", "Candidate"), ("current", "Current"), ("retired", "Retired")], default="candidate", max_length=12)),
                ("activated_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["name", "-version"]},
        ),
        migrations.AddConstraint(
            model_name="promptartifact",
            constraint=models.UniqueConstraint(fields=("name", "version"), name="unique_prompt_name_version"),
        ),
    ]
