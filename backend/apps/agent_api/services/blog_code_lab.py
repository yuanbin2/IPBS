"""Workspace-scoped configuration only. Reader code never executes in Django."""

from urllib.parse import urlsplit

from django.conf import settings

from ..models import BlogCodeLabPolicy

LANGUAGES = {"python", "javascript"}
LIMITS = {
    "execution_ms": 10000,
    "startup_ms": 30000,
    "code_bytes": 65536,
    "stdin_bytes": 65536,
    "output_bytes": 65536,
    "output_events": 2000,
}
RUNTIME_VERSION = "code-lab-v2-10s-py0277-js0320"


def runtime_origin():
    origin = settings.BLOG_CODE_LAB_ORIGIN
    try:
        parsed = urlsplit(origin)
    except ValueError:
        return ""
    local = settings.LOCAL_MODE and parsed.hostname in {"127.0.0.1", "localhost"} and parsed.scheme == "http"
    if (
        (parsed.scheme != "https" and not local)
        or not parsed.netloc
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
    ):
        return ""
    return origin


def deployment_available():
    return bool(settings.BLOG_CODE_LAB_AVAILABLE and runtime_origin())


def serialize_policy(policy):
    return {
        "enabled": policy.enabled if policy else False,
        "version": policy.version if policy else 0,
        "languages": policy.languages if policy else ["python", "javascript"],
        "default_language": policy.default_language if policy else "python",
        "deployment_available": deployment_available(),
        "runtime_origin": runtime_origin(),
        "categories": (
            [
                {
                    "category_id": rule.category_id,
                    "languages": rule.languages,
                    "default_language": rule.default_language,
                }
                for rule in policy.category_rules.order_by("category_id")
            ]
            if policy
            else []
        ),
    }


def valid_category_rule(rule):
    return bool(
        rule
        and isinstance(rule.languages, list)
        and rule.languages
        and all(isinstance(language, str) and language in LANGUAGES for language in rule.languages)
        and rule.default_language in rule.languages
    )


def workspace_capabilities(workspace_key):
    policy = BlogCodeLabPolicy.objects.filter(workspace_key=workspace_key).first()
    valid = valid_category_rule(policy)
    available = deployment_available()
    enabled = bool(available and policy and policy.enabled and valid)
    return {
        "enabled": enabled,
        "languages": policy.languages if valid else ["python", "javascript"],
        "default_language": policy.default_language if valid else "python",
        "policy_version": policy.version if policy else 0,
        "runtime_origin": runtime_origin() if enabled else "",
        "runtime_manifest_version": RUNTIME_VERSION,
        "limits": LIMITS,
        "reason": None if enabled else "runtime_unavailable" if not available else "workspace_disabled",
    }


def enabled_category_ids(workspace_key):
    """One policy lookup per discovery page, rather than one per article card."""
    if not deployment_available():
        return set()
    policy = BlogCodeLabPolicy.objects.filter(workspace_key=workspace_key, enabled=True).first()
    if not policy or not valid_category_rule(policy):
        return set()
    return {
        rule.category_id
        for rule in policy.category_rules.all()
        if valid_category_rule(rule) and set(rule.languages) <= set(policy.languages)
    }


def article_policy(article):
    policy = BlogCodeLabPolicy.objects.filter(workspace_key=article.workspace_key).first()
    rule = (
        policy.category_rules.filter(category_id=article.category_id).first()
        if policy and article.category_id
        else None
    )
    valid_rule = (
        valid_category_rule(rule) and valid_category_rule(policy) and set(rule.languages) <= set(policy.languages)
    )
    enabled = bool(
        deployment_available() and policy and policy.enabled and valid_rule and article.code_lab_mode != "disabled"
    )
    return {
        "enabled": enabled,
        "languages": rule.languages if enabled else [],
        "default_language": rule.default_language if enabled else None,
        "policy_version": policy.version if policy else 0,
        "runtime_origin": runtime_origin() if enabled else "",
        "runtime_manifest_version": RUNTIME_VERSION,
        "limits": LIMITS,
    }
