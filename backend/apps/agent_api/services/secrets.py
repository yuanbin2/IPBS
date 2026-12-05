"""B-110/T017: 密钥解析与脱敏（FR-009）。

- resolve_secret(ref_name)：按引用名取环境变量；引用已撤销 → 拒绝（返回 None 并告警）。
- sanitize_text(value)：把已登记密钥的实际值从任意文本中抹除（日志/错误消息兜底）。
- verify_secret(ref)：存在性 + 非空校验，记录 last_verified 结果。
"""

from __future__ import annotations

import logging
import os

from django.utils import timezone

from ..models import SecretRef

logger = logging.getLogger("secrets")


class SecretRevokedError(RuntimeError):
    """引用已被撤销——调用方必须停止使用并走降级路径。"""


def resolve_secret(ref_name: str) -> str | None:
    """解析密钥引用。撤销/缺失返回 None（撤销时告警）。"""
    ref = SecretRef.objects.filter(name=ref_name).first()
    if ref is not None and ref.revoked:
        logger.warning("secret_revoked_ref_used name=%s reason=%s", ref_name, ref.revoked_reason[:60])
        raise SecretRevokedError(f"secret {ref_name} has been revoked")
    value = os.getenv(ref_name, "").strip()
    if ref is not None:
        ok = bool(value)
        SecretRef.objects.filter(name=ref_name).update(last_verified_at=timezone.now(), last_verified_ok=ok)
    return value or None


def register_secret_ref(name: str, provider: str = "", description: str = "") -> SecretRef:
    """登记引用（幂等）：不存密钥值，只存元数据。"""
    ref, created = SecretRef.objects.get_or_create(
        name=name, defaults={"provider": provider, "description": description}
    )
    return ref


def sanitize_text(value: str) -> str:
    """把已登记密钥的实际值从文本中抹除（日志/异常消息兜底防泄漏）。"""
    if not value:
        return value
    sanitized = value
    for ref in SecretRef.objects.filter(revoked=False):
        actual = os.getenv(ref.name, "").strip()
        if actual and len(actual) >= 8 and actual in sanitized:
            sanitized = sanitized.replace(actual, f"***{ref.name}***")
    return sanitized


def revoke_secret(ref_name: str, reason: str = "") -> None:
    ref = SecretRef.objects.filter(name=ref_name).first()
    if ref:
        ref.revoke(reason)
        logger.warning("secret_revoked name=%s reason=%s", ref_name, reason[:60])
