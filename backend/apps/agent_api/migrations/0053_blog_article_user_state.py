from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("agent_api", "0052_code_lab_workspace"),
    ]

    operations = [
        migrations.CreateModel(
            name="BlogArticleUserState",
            fields=[
                ("id", models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("bookmarked", models.BooleanField(default=False)),
                ("last_read_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "article",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="user_states",
                        to="agent_api.blogarticle",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="blog_article_states",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "indexes": [
                    models.Index(fields=["user", "bookmarked"], name="blog_user_state_bookm_idx"),
                    models.Index(fields=["user", "last_read_at"], name="blog_user_state_readd_idx"),
                ],
            },
        ),
        migrations.AddConstraint(
            "blogarticleuserstate",
            models.UniqueConstraint(fields=["user", "article"], name="uniq_blog_user_article_state"),
        ),
    ]
