"""B-091: 本地保存文章后近实时 push 到线上（仅 LOCAL_MODE 生效）。

fire-and-forget：子线程执行，失败只写日志，绝不影响保存主流程。
"""

import logging
import threading

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import BlogArticle

logger = logging.getLogger("blog_sync")


@receiver(post_save, sender=BlogArticle, dispatch_uid="blog_sync_local_push")
def push_article_on_save(sender, instance, created, **kwargs):
    from django.conf import settings

    if not getattr(settings, "LOCAL_MODE", False):
        return
    if not getattr(settings, "BLOG_SYNC_TARGET_URL", ""):
        return

    def _worker():
        try:
            from .services.blog_sync import push_local_changes

            logger.info(push_local_changes())
        except Exception as exc:  # 同步失败绝不影响本地保存
            logger.warning("blog sync push failed: %s", str(exc)[:200])

    threading.Thread(target=_worker, daemon=True, name="blog-sync-push").start()
