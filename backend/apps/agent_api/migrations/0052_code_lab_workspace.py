from django.db import migrations, models

import apps.agent_api.models.blog


def derive_languages(apps, schema_editor):
    Policy = apps.get_model("agent_api", "BlogCodeLabPolicy")
    for policy in Policy.objects.all().iterator():
        languages = set()
        for rule in policy.category_rules.all():
            if (
                isinstance(rule.languages, list)
                and rule.languages
                and all(isinstance(item, str) and item in {"python", "javascript"} for item in rule.languages)
                and rule.default_language in rule.languages
            ):
                languages.update(rule.languages)
        policy.languages = [item for item in ["python", "javascript"] if item in languages]
        if not policy.languages:
            policy.enabled = False
            policy.languages = ["python", "javascript"]
        policy.default_language = policy.languages[0]
        # Invalidate clients holding a pre-migration snapshot.
        policy.version += 1
        policy.save(update_fields=["languages", "default_language", "enabled", "version"])


class Migration(migrations.Migration):
    dependencies = [("agent_api", "0051_code_lab_audit")]
    operations = [
        migrations.AddField(
            model_name="blogcodelabpolicy",
            name="languages",
            field=models.JSONField(default=apps.agent_api.models.blog.default_code_lab_languages),
        ),
        migrations.AddField(
            model_name="blogcodelabpolicy",
            name="default_language",
            field=models.CharField(default="python", max_length=12),
        ),
        migrations.RunPython(derive_languages, migrations.RunPython.noop),
    ]
