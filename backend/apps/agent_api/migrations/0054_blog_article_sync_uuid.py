from django.db import migrations, models
import uuid


def backfill_uuids(apps, schema_editor):
    BlogArticle = apps.get_model("agent_api", "BlogArticle")
    for article in BlogArticle.objects.filter(sync_uuid__isnull=True):
        article.sync_uuid = uuid.uuid4()
        article.save(update_fields=["sync_uuid"])


class Migration(migrations.Migration):

    dependencies = [
        ("agent_api", "0053_blog_article_user_state"),
    ]

    operations = [
        migrations.AddField(
            model_name="blogarticle",
            name="sync_uuid",
            field=models.UUIDField(default=uuid.uuid4, editable=False, null=True, unique=True),
        ),
        migrations.RunPython(backfill_uuids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="blogarticle",
            name="sync_uuid",
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
    ]
