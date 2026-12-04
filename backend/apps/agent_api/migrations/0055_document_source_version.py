from django.db import migrations, models


def backfill_fingerprints(apps, schema_editor):
    """存量文档回填内容指纹（sha256 前 16 位，与运行时算法一致）。"""
    import hashlib

    Document = apps.get_model("agent_api", "Document")
    for doc in Document.objects.all().iterator():
        if not doc.content_fingerprint and doc.content_text:
            doc.content_fingerprint = hashlib.sha256(doc.content_text.encode("utf-8")).hexdigest()[:16]
            doc.save(update_fields=["content_fingerprint"])


class Migration(migrations.Migration):

    dependencies = [
        ("agent_api", "0054_blog_article_sync_uuid"),
    ]

    operations = [
        migrations.AddField(
            model_name="document",
            name="source_version",
            field=models.PositiveIntegerField(default=1),
        ),
        migrations.AddField(
            model_name="document",
            name="content_fingerprint",
            field=models.CharField(max_length=64, blank=True, default=""),
        ),
        migrations.AddField(
            model_name="document",
            name="tombstone",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="document",
            name="tombstone_reason",
            field=models.CharField(max_length=120, blank=True, default=""),
        ),
        migrations.AddIndex(
            model_name="document",
            index=models.Index(fields=["knowledge_base", "content_fingerprint"], name="doc_kb_fingerprint_idx"),
        ),
        migrations.AddIndex(
            model_name="document",
            index=models.Index(fields=["tombstone"], name="doc_tombstone_idx"),
        ),
        migrations.RunPython(backfill_fingerprints, migrations.RunPython.noop),
    ]
