"""B-091: 本地↔服务器文章增量双向同步（LWW 冲突策略 + 两段式图片传输）。

设计要点：
- 稳定键 sync_uuid（slug 可改名，不能做跨环境主键）；updated_at 水位线做增量。
- 冲突策略 LWW：updated_at 新者胜；不自动删除（两端删除独立，安全优先）。
- 图片两段式：先发 manifest（文件名+sha256），对端只回缺失名单，再传内容。
- 同步只覆盖文章本体；评论/浏览量/知识库向量化是各端自己的数据，不参与。
"""

import base64
import hashlib
import json
import re
from pathlib import Path

from django.core.files.base import ContentFile

from ..models import ArticleCategory, ArticleTag, BlogArticle

IMAGE_URL_RE = re.compile(r"/media/blog/([\w\-.]+)")
MAX_PUSH_BYTES = 32 * 1024 * 1024
SYNC_FIELDS = [
    "slug", "title", "summary", "content", "status", "author_name",
    "code_lab_mode", "cover_image", "updated_at",
]


def _image_names(*texts) -> list[str]:
    names: list[str] = []
    for text in texts:
        if not text:
            continue
        for name in IMAGE_URL_RE.findall(text):
            if name not in names:
                names.append(name)
    return names


def _image_sha256(name: str) -> str | None:
    from django.core.files.storage import storages

    storage = storages["blog_media"]
    try:
        with storage.open(f"blog/{name}", "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()[:32]
    except Exception:
        return None


def serialize_change(article: BlogArticle) -> dict:
    """文章 → 同步变更（元数据 + 引用图片清单，不含图片内容）。"""
    names = _image_names(article.content, article.cover_image)
    images = []
    for name in names:
        sha = _image_sha256(name)
        if sha:
            images.append({"name": name, "sha256": sha})
    return {
        "sync_uuid": str(article.sync_uuid),
        "slug": article.slug,
        "title": article.title,
        "summary": article.summary,
        "content": article.content,
        "status": article.status,
        "author_name": article.author_name,
        "code_lab_mode": article.code_lab_mode,
        "cover_image": article.cover_image,
        "category": article.category.name if article.category else "",
        "tags": list(article.tags.values_list("name", flat=True)),
        "updated_at": article.updated_at.isoformat(),
        "images": images,
    }


def changed_articles(since_iso: str | None):
    qs = BlogArticle.objects.select_related("category").prefetch_related("tags")
    if since_iso:
        from django.utils.dateparse import parse_datetime

        since = parse_datetime(since_iso)
        if since:
            qs = qs.filter(updated_at__gt=since)
    return qs.order_by("updated_at")


def _ensure_image(name: str, data_b64: str) -> bool:
    from django.core.files.storage import storages

    storage = storages["blog_media"]
    key = f"blog/{name}"
    if storage.exists(key):
        return False
    storage.save(key, ContentFile(base64.b64decode(data_b64)))
    return True


def _resolve_category(name: str):
    if not name:
        return None
    return ArticleCategory.objects.get_or_create(name=name[:80])[0]


def apply_change(change: dict) -> tuple[str, str]:
    """应用单条变更，返回 (result, slug)。result: created/updated/skipped-lww。"""
    incoming_at = change.get("updated_at")
    from django.utils.dateparse import parse_datetime

    incoming_dt = parse_datetime(incoming_at) if incoming_at else None
    images = change.get("images") or {}
    if isinstance(images, list):
        images = {}  # 清单形态（name+sha）不含内容，图片按需另行传输
    for name in _image_names(change.get("content", ""), change.get("cover_image", "")):
        data = images.get(name)
        if data:
            _ensure_image(name, data)
    article = BlogArticle.objects.filter(sync_uuid=change["sync_uuid"]).first()
    if article is None:
        # B-091: 同 slug 已存在但 uuid 不同 = ZIP 导入时代形成的两端双身份 → 合并认领，
        # 避免 slug 唯一约束冲突；合并后按 LWW 走 updated 路径。
        clash = BlogArticle.objects.filter(slug=change.get("slug")).first()
        if clash is not None:
            clash.sync_uuid = change["sync_uuid"]
            clash.save(update_fields=["sync_uuid"])
            article = clash
            created = False
        else:
            article = BlogArticle(sync_uuid=change["sync_uuid"])
            created = True
    else:
        created = False
        if incoming_dt and article.updated_at >= incoming_dt:
            return ("skipped-lww", article.slug)
    article.slug = change.get("slug") or article.slug
    article.title = change.get("title") or article.title
    article.summary = change.get("summary", "")
    article.content = change.get("content", "")
    status = change.get("status")
    if status in BlogArticle.Status.values:
        article.status = status
    article.author_name = change.get("author_name", "")
    article.code_lab_mode = change.get("code_lab_mode") or "inherit"
    article.cover_image = change.get("cover_image", "")
    article.category = _resolve_category(change.get("category", ""))
    article.save()
    article.tags.set([ArticleTag.objects.get_or_create(name=n[:60])[0] for n in change.get("tags", [])])
    if incoming_dt:
        BlogArticle.objects.filter(pk=article.pk).update(updated_at=incoming_dt)
    return ("created" if created else "updated", article.slug)


def missing_images(article: BlogArticle, remote_list: list[dict]) -> list[dict]:
    """对端报告缺失的图片 → 返回 {name: base64}（受 MAX_PUSH_BYTES 约束）。"""
    want = {item["name"] for item in remote_list}
    payload = {}
    total = 0
    from django.core.files.storage import storages

    storage = storages["blog_media"]
    for name in want:
        try:
            with storage.open(f"blog/{name}", "rb") as handle:
                raw = handle.read()
        except Exception:
            continue
        encoded = base64.b64encode(raw).decode()
        total += len(encoded)
        if total > MAX_PUSH_BYTES:
            break
        payload[name] = encoded
    return payload
"""B-091: 本地↔服务器文章增量双向同步（LWW 冲突策略 + 两段式图片传输）。

设计要点：
- 稳定键 sync_uuid（slug 可改名，不能做跨环境主键）；updated_at 水位线做增量。
- 冲突策略 LWW：updated_at 新者胜；不自动删除（两端删除独立，安全优先）。
- 图片两段式：先发 manifest（文件名+sha256），对端只回缺失名单，再传内容。
- 同步只覆盖文章本体；评论/浏览量/知识库向量化是各端自己的数据，不参与。
"""

import base64
import hashlib
import json
import re
from pathlib import Path

from django.core.files.base import ContentFile

from ..models import ArticleCategory, ArticleTag, BlogArticle

IMAGE_URL_RE = re.compile(r"/media/blog/([\w\-.]+)")
MAX_PUSH_BYTES = 32 * 1024 * 1024
SYNC_FIELDS = [
    "slug", "title", "summary", "content", "status", "author_name",
    "code_lab_mode", "cover_image", "updated_at",
]


def _image_names(*texts) -> list[str]:
    names: list[str] = []
    for text in texts:
        if not text:
            continue
        for name in IMAGE_URL_RE.findall(text):
            if name not in names:
                names.append(name)
    return names


def _image_sha256(name: str) -> str | None:
    from django.core.files.storage import storages

    storage = storages["blog_media"]
    try:
        with storage.open(f"blog/{name}", "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()[:32]
    except Exception:
        return None


def serialize_change(article: BlogArticle) -> dict:
    """文章 → 同步变更（元数据 + 引用图片清单，不含图片内容）。"""
    names = _image_names(article.content, article.cover_image)
    images = []
    for name in names:
        sha = _image_sha256(name)
        if sha:
            images.append({"name": name, "sha256": sha})
    return {
        "sync_uuid": str(article.sync_uuid),
        "slug": article.slug,
        "title": article.title,
        "summary": article.summary,
        "content": article.content,
        "status": article.status,
        "author_name": article.author_name,
        "code_lab_mode": article.code_lab_mode,
        "cover_image": article.cover_image,
        "category": article.category.name if article.category else "",
        "tags": list(article.tags.values_list("name", flat=True)),
        "updated_at": article.updated_at.isoformat(),
        "images": images,
    }


def changed_articles(since_iso: str | None):
    qs = BlogArticle.objects.select_related("category").prefetch_related("tags")
    if since_iso:
        from django.utils.dateparse import parse_datetime

        since = parse_datetime(since_iso)
        if since:
            qs = qs.filter(updated_at__gt=since)
    return qs.order_by("updated_at")


def _ensure_image(name: str, data_b64: str) -> bool:
    from django.core.files.storage import storages

    storage = storages["blog_media"]
    key = f"blog/{name}"
    if storage.exists(key):
        return False
    storage.save(key, ContentFile(base64.b64decode(data_b64)))
    return True


def _resolve_category(name: str):
    if not name:
        return None
    return ArticleCategory.objects.get_or_create(name=name[:80])[0]


def apply_change(change: dict) -> tuple[str, str]:
    """应用单条变更，返回 (result, slug)。result: created/updated/skipped-lww。"""
    incoming_at = change.get("updated_at")
    from django.utils.dateparse import parse_datetime

    incoming_dt = parse_datetime(incoming_at) if incoming_at else None
    for name in _image_names(change.get("content", ""), change.get("cover_image", "")):
        data = (change.get("images") or {}).get(name)
        if data:
            _ensure_image(name, data)
    article = BlogArticle.objects.filter(sync_uuid=change["sync_uuid"]).first()
    if article is None:
        article = BlogArticle(sync_uuid=change["sync_uuid"])
        created = True
    else:
        created = False
        if incoming_dt and article.updated_at >= incoming_dt:
            return ("skipped-lww", article.slug)
    article.slug = change.get("slug") or article.slug
    article.title = change.get("title") or article.title
    article.summary = change.get("summary", "")
    article.content = change.get("content", "")
    status = change.get("status")
    if status in BlogArticle.Status.values:
        article.status = status
    article.author_name = change.get("author_name", "")
    article.code_lab_mode = change.get("code_lab_mode") or "inherit"
    article.cover_image = change.get("cover_image", "")
    article.category = _resolve_category(change.get("category", ""))
    article.save()
    article.tags.set([ArticleTag.objects.get_or_create(name=n[:60])[0] for n in change.get("tags", [])])
    if incoming_dt:
        BlogArticle.objects.filter(pk=article.pk).update(updated_at=incoming_dt)
    return ("created" if created else "updated", article.slug)


def missing_images(article: BlogArticle, remote_list: list[dict]) -> list[dict]:
    """对端报告缺失的图片 → 返回 {name: base64}（受 MAX_PUSH_BYTES 约束）。"""
    want = {item["name"] for item in remote_list}
    payload = {}
    total = 0
    from django.core.files.storage import storages

    storage = storages["blog_media"]
    for name in want:
        try:
            with storage.open(f"blog/{name}", "rb") as handle:
                raw = handle.read()
        except Exception:
            continue
        encoded = base64.b64encode(raw).decode()
        total += len(encoded)
        if total > MAX_PUSH_BYTES:
            break
        payload[name] = encoded
    return payload


def _watermark_file():
    from django.conf import settings

    return Path(settings.BASE_DIR) / ".sync-watermark.json"


def _load_watermark() -> dict:
    file = _watermark_file()
    if file.exists():
        return json.loads(file.read_text(encoding="utf-8"))
    return {"pushed_at": None, "pulled_at": None}


def _save_watermark(data: dict) -> None:
    _watermark_file().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _local_image_payload(names) -> dict:
    from django.core.files.storage import storages

    payload, total = {}, 0
    for name in names:
        try:
            with storages["blog_media"].open(f"blog/{name}", "rb") as handle:
                raw = handle.read()
        except Exception:
            continue
        encoded = base64.b64encode(raw).decode()
        total += len(encoded)
        if total > MAX_PUSH_BYTES:
            break
        payload[name] = encoded
    return payload



def _sync_credentials() -> tuple[str, str]:
    """线上地址 + 登录凭据（.env: BLOG_SYNC_TARGET_URL/USERNAME/PASSWORD）。"""
    from django.conf import settings

    target = str(getattr(settings, "BLOG_SYNC_TARGET_URL", "") or "").rstrip("/")
    username = str(getattr(settings, "BLOG_SYNC_USERNAME", "") or "")
    password = str(getattr(settings, "BLOG_SYNC_PASSWORD", "") or "")
    if not (target and username and password):
        raise RuntimeError("Set BLOG_SYNC_TARGET_URL / BLOG_SYNC_USERNAME / BLOG_SYNC_PASSWORD")
    return target, username, password


def _sync_headers() -> tuple[dict, str]:
    import requests as _requests

    target, username, password = _sync_credentials()
    response = _requests.post(
        f"{target}/api/agent/auth/login/",
        json={"username": username, "password": password},
        timeout=20,
    )
    response.raise_for_status()
    access = response.json().get("access")
    if not access:
        raise RuntimeError("sync login failed: no access token")
    return {"Authorization": f"Bearer {access}", "Content-Type": "application/json"}, target


def _watermark_file():
    from django.conf import settings

    return Path(settings.BASE_DIR) / ".sync-watermark.json"


def _load_watermark() -> dict:
    file = _watermark_file()
    if file.exists():
        return json.loads(file.read_text(encoding="utf-8"))
    return {"pushed_at": None, "pulled_at": None}


def _save_watermark(data: dict) -> None:
    _watermark_file().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _local_image_payload(names) -> dict:
    from django.core.files.storage import storages

    payload, total = {}, 0
    for name in names:
        try:
            with storages["blog_media"].open(f"blog/{name}", "rb") as handle:
                raw = handle.read()
        except Exception:
            continue
        encoded = base64.b64encode(raw).decode()
        total += len(encoded)
        if total > MAX_PUSH_BYTES:
            break
        payload[name] = encoded
    return payload


def push_local_changes() -> str:
    """本地变更 → 线上（两段式）。返回摘要行。"""
    import requests

    headers, target = _sync_headers()
    watermark = _load_watermark()
    articles = list(changed_articles(watermark.get("pushed_at"))[:200])
    if not articles:
        return "push: nothing changed"
    changes = [serialize_change(a) for a in articles]
    response = requests.post(
        f"{target}/api/agent/blog/sync/manifests/", json={"changes": changes}, headers=headers, timeout=30
    )
    response.raise_for_status()
    needed = set(response.json().get("needed_images", []))
    for change in changes:
        names = [item["name"] for item in change.get("images", []) if item["name"] in needed]
        change["images"] = _local_image_payload(names)
    response = requests.post(
        f"{target}/api/agent/blog/sync/apply/", json={"changes": changes}, headers=headers, timeout=180
    )
    response.raise_for_status()
    report = response.json()
    failed = report.get("failed", [])
    # B-091 修正：只有零失败才推进水位，否则失败条目会被永久跳过。
    if not failed:
        watermark["pushed_at"] = max((c["updated_at"] for c in changes), default=watermark.get("pushed_at"))
        _save_watermark(watermark)
    details = "; ".join(f"{item.get('slug')}: {item.get('error', '')[:80]}" for item in failed[:3])
    return (
        f"push: applied={len(report.get('applied', []))} skipped={len(report.get('skipped', []))} "
        f"failed={len(failed)} {details}"
    )


def pull_remote_changes() -> str:
    """线上变更 → 本地（LWW 应用）。返回摘要行。"""
    import requests

    from django.utils.dateparse import parse_datetime

    headers, target = _sync_headers()
    watermark = _load_watermark()
    since = watermark.get("pulled_at")
    query = f"?since={since}" if since else ""
    response = requests.get(f"{target}/api/agent/blog/sync/changes/{query}", headers=headers, timeout=60)
    response.raise_for_status()
    payload = response.json()
    changes = payload.get("changes", [])
    if not changes:
        return "pull: nothing changed"
    from django.core.files.storage import storages

    missing = []
    for change in changes:
        for item in change.get("images", []):
            if not storages["blog_media"].exists(f"blog/{item['name']}"):
                missing.append(item["name"])
    if missing:
        fetched = requests.post(
            f"{target}/api/agent/blog/sync/fetch-images/",
            json={"names": missing}, headers=headers, timeout=180,
        )
        fetched.raise_for_status()
        images = fetched.json().get("images", {})
        for change in changes:
            # 统一覆盖为 dict（含缺失图内容；本地已有的图不在 dict 里 → apply 时跳过落盘）
            change["images"] = images
    applied, skipped, failed = [], [], []
    for change in changes:
        try:
            result, slug = apply_change(change)
            (applied if result in {"created", "updated"} else skipped).append(f"{result}:{slug}")
        except Exception as exc:
            failed.append(f"{change.get('slug')}: {str(exc)[:120]}")
    watermark["pulled_at"] = payload.get("server_time") or max(
        (c["updated_at"] for c in changes), default=watermark.get("pulled_at")
    )
    _save_watermark(watermark)
    detail = "; ".join(applied[:5] + failed[:3])
    return f"pull: applied={len(applied)} skipped={len(skipped)} failed={len(failed)} {detail}"
