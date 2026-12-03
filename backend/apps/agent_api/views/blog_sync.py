"""B-091: 同步 API（admin only）。两段式：manifests/apply 与 changes/fetch-images。"""

from rest_framework import status
from rest_framework.response import Response
from django.utils.timezone import now
from rest_framework.views import APIView

from ..services.blog_sync import apply_change, changed_articles, missing_images, serialize_change
from .blog_public import jwt_user_from_request


def _require_admin(request):
    user = jwt_user_from_request(request)
    if user is None or not user.is_authenticated:
        return None, Response({"detail": "请先登录", "code": "not_authenticated"}, status=status.HTTP_401_UNAUTHORIZED)
    if getattr(getattr(user, "agent_profile", None), "role", None) not in {"admin", "ADMIN"}:
        return None, Response({"detail": "仅管理员可同步", "code": "forbidden"}, status=status.HTTP_403_FORBIDDEN)
    return user, None


class BlogSyncManifestsView(APIView):
    """push 第一段：变更清单（含图片 sha），返回每条的处置与缺失图片名单。"""

    def post(self, request):
        user, error = _require_admin(request)
        if error:
            return error
        results = []
        needed: dict[str, dict] = {}
        for change in request.data.get("changes", []):
            images = change.get("images") or []
            missing = []
            for item in images:
                name, sha = item.get("name"), item.get("sha256")
                from django.core.files.storage import storages

                if not storages["blog_media"].exists(f"blog/{name}"):
                    missing.append(name)
                else:
                    needed[name] = {"sha256": sha, "slug": change.get("slug")}
            if missing:
                needed.update({m: {"sha256": next(i["sha256"] for i in images if i["name"] == m), "slug": change.get("slug")} for m in missing})
            results.append({"sync_uuid": change.get("sync_uuid"), "slug": change.get("slug"), "needs_images": missing})
        return Response({"results": results, "needed_images": list(needed.keys())})


class BlogSyncApplyView(APIView):
    """push 第二段：带齐缺失图片后应用变更（LWW）。"""

    def post(self, request):
        user, error = _require_admin(request)
        if error:
            return error
        applied, skipped, failed = [], [], []
        for change in request.data.get("changes", []):
            try:
                result, slug = apply_change(change)
                (applied if result in {"created", "updated"} else skipped).append({"result": result, "slug": slug})
            except Exception as exc:
                import traceback
                failed.append({"slug": change.get("slug"), "error": traceback.format_exc()[-700:]})  # B-091 临时调试
        return Response({"applied": applied, "skipped": skipped, "failed": failed})


class BlogSyncChangesView(APIView):
    """pull 第一段：since 之后的变更清单（元数据+图片 sha）。"""

    def get(self, request):
        user, error = _require_admin(request)
        if error:
            return error
        since = request.query_params.get("since")
        changes = [serialize_change(a) for a in changed_articles(since)[:200]]
        return Response({"changes": changes, "server_time": now().isoformat()})


class BlogSyncFetchImagesView(APIView):
    """pull 第二段：按名单取图片内容（base64）。"""

    def post(self, request):
        user, error = _require_admin(request)
        if error:
            return error
        names = [n for n in request.data.get("names", []) if isinstance(n, str)][:200]
        return Response({"images": missing_images_from_names(names)})


def missing_images_from_names(names):
    from django.core.files.storage import storages
    import base64

    payload = {}
    storage = storages["blog_media"]
    total = 0
    for name in names:
        try:
            with storage.open(f"blog/{name}", "rb") as handle:
                raw = handle.read()
        except Exception:
            continue
        encoded = base64.b64encode(raw).decode()
        total += len(encoded)
        if total > 32 * 1024 * 1024:
            break
        payload[name] = encoded
    return payload
