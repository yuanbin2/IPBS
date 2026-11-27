from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView

from agent.security import context_from_request, jwt_user_from_request

from ..exceptions import ErrorCode
from ..models import ArticleCategory, BlogArticle, BlogCodeLabCategoryRule, BlogCodeLabPolicy, SecurityAuditEvent
from ..services.blog_code_lab import LANGUAGES, article_policy, serialize_policy, workspace_capabilities
from .common import error_response, get_workspace_key


class BlogCodeLabPolicyView(APIView):
    authentication_classes = []
    permission_classes = []

    def principal(self, request):
        user = jwt_user_from_request(request)
        if user is None:
            return None, error_response("请先登录", ErrorCode.NOT_AUTHENTICATED, 401)
        if user.agent_profile.role != "admin":
            return None, error_response("只有管理员可以配置代码实验台", ErrorCode.FORBIDDEN, 403)
        return user, None

    def get(self, request):
        user, error = self.principal(request)
        if error is not None:
            return error
        policy = BlogCodeLabPolicy.objects.filter(workspace_key=user.agent_profile.workspace_key).first()
        return Response(serialize_policy(policy))

    @transaction.atomic
    def put(self, request):
        user, error = self.principal(request)
        if error is not None:
            return error
        if len(request.body) > 32768:
            return error_response("配置内容超过 32 KiB", ErrorCode.VALIDATION_ERROR, 400)
        data = request.data
        try:
            if not isinstance(data, dict) or set(data) - {
                "enabled",
                "expected_version",
                "categories",
                "languages",
                "default_language",
            }:
                raise ValueError("配置字段无效")
            version, enabled, categories = data.get("expected_version"), data.get("enabled"), data.get("categories")
            if type(version) is not int or version < 0 or type(enabled) is not bool:
                raise ValueError("版本号或开关格式无效")
            if not isinstance(categories, list) or len(categories) > 100:
                raise ValueError("分类规则最多 100 项")
            seen = set()
            for rule in categories:
                if not isinstance(rule, dict) or set(rule) != {"category_id", "languages", "default_language"}:
                    raise ValueError("分类规则字段无效")
                category_id, languages = rule["category_id"], rule["languages"]
                if (
                    type(category_id) is not int
                    or category_id in seen
                    or not ArticleCategory.objects.filter(pk=category_id).exists()
                ):
                    raise ValueError("分类不存在或重复")
                seen.add(category_id)
                if (
                    not isinstance(languages, list)
                    or not languages
                    or any(type(item) is not str or item not in LANGUAGES for item in languages)
                    or len(set(languages)) != len(languages)
                ):
                    raise ValueError("语言列表无效")
                if rule["default_language"] not in languages:
                    raise ValueError("默认语言必须属于允许的语言")
            if ("languages" in data) != ("default_language" in data):
                raise ValueError("工作空间语言和默认语言须同时提供")
        except ValueError as exc:
            return error_response(str(exc), ErrorCode.VALIDATION_ERROR, 400)
        workspace = user.agent_profile.workspace_key
        policy = BlogCodeLabPolicy.objects.select_for_update().filter(workspace_key=workspace).first()
        if (policy is None and version != 0) or (policy is not None and policy.version != version):
            return error_response("配置已被更新，请重新加载后再保存", "CODE_LAB_POLICY_CONFLICT", 409)
        if "languages" in data:
            languages, default_language = data["languages"], data["default_language"]
        elif policy and policy.version:
            languages, default_language = policy.languages, policy.default_language
        else:
            languages = [
                item for item in ["python", "javascript"] if any(item in rule["languages"] for rule in categories)
            ]
            if not languages and enabled:
                return error_response("请配置工作空间允许的语言", ErrorCode.VALIDATION_ERROR, 400)
            languages = languages or ["python", "javascript"]
            default_language = languages[0]
        if (
            not isinstance(languages, list)
            or not languages
            or any(type(item) is not str or item not in LANGUAGES for item in languages)
            or len(set(languages)) != len(languages)
            or default_language not in languages
        ):
            return error_response("工作空间语言或默认语言无效", ErrorCode.VALIDATION_ERROR, 400)
        if any(not set(rule["languages"]) <= set(languages) for rule in categories):
            return error_response("分类语言必须属于工作空间允许的语言", ErrorCode.VALIDATION_ERROR, 400)
        if policy is None:
            policy, _ = BlogCodeLabPolicy.objects.get_or_create(workspace_key=workspace)
            policy = BlogCodeLabPolicy.objects.select_for_update().get(pk=policy.pk)
            if policy.version != version:
                return error_response("配置已被更新，请重新加载后再保存", "CODE_LAB_POLICY_CONFLICT", 409)
        old_languages = policy.languages
        policy.languages, policy.default_language = languages, default_language
        policy.enabled, policy.version, policy.updated_by = enabled, version + 1, user
        policy.save()
        policy.category_rules.all().delete()
        BlogCodeLabCategoryRule.objects.bulk_create(
            [
                BlogCodeLabCategoryRule(
                    policy=policy,
                    category_id=rule["category_id"],
                    languages=rule["languages"],
                    default_language=rule["default_language"],
                )
                for rule in categories
            ]
        )
        SecurityAuditEvent.objects.create(
            event_type=SecurityAuditEvent.EventType.CODE_LAB_POLICY_UPDATED,
            actor=user.username,
            role="admin",
            workspace_key=workspace,
            path=request.path,
            metadata={
                "old_version": version,
                "new_version": policy.version,
                "category_ids": sorted(seen),
                "old_languages": old_languages,
                "languages": languages,
            },
        )
        return Response(serialize_policy(policy))


class BlogCodeLabCapabilitiesView(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        response = Response(workspace_capabilities(get_workspace_key(request)))
        response["Cache-Control"] = "no-store"
        return response


class BlogCodeLabArticlePolicyView(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request, slug):
        article = get_object_or_404(BlogArticle, slug=slug, workspace_key=get_workspace_key(request))
        context = context_from_request(request)
        private = context.authenticated and (
            context.role in {"admin", "operator"} or context.actor.casefold() == article.author_name.casefold()
        )
        if article.status != "published" and not private:
            raise Http404
        response = Response({"code_lab": article_policy(article), "publication_version": article.publication_version})
        response["Cache-Control"] = "no-store"
        return response
