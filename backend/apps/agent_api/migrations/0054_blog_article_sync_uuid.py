from django.db import migrations, models
import uuid


def backfill_uuids(apps, schema_editor):
    BlogArticle = apps.get_model("agent_api", "BlogArticle")
    for article in BlogArticle.objects.all().iterator():
        if article.sync_uuid is None:
            article.sync_uuid = uuid.uuid4()
            article.save(update_fields=["sync_uuid"])


class Migration(migrations.Migration):

    dependencies = [
        ("agent_api", "0053_blog_article_user_state"),
    ]

    operations = [
        # 1) 先加可空列（不给 callable default——否则 schema 层回填全是同一个值）
        migrations.AddField(
            model_name="blogarticle",
            name="sync_uuid",
            field=models.UUIDField(null=True, editable=False),
        ),
        # 2) 逐行独立回填
        migrations.RunPython(backfill_uuids, migrations.RunPython.noop),
        # 3) 回填完成后再收紧 unique + NOT NULL
        migrations.AlterField(
            model_name="blogarticle",
            name="sync_uuid",
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
    ]
