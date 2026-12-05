"""B-110/T017: 密钥引用治理（FR-009）——DB 不落密钥明文。

secret_ref 模式：数据库只存「环境变量引用名 + 治理元数据」（轮换时间、撤销状态、
最近校验），真正的密钥值始终留在 .env/密钥管理服务里。解析时按引用名取 env，
已撤销的引用拒绝解析。日志脱敏工具兜底防泄漏。
"""

from django.db import models
from django.utils import timezone


class SecretRef(models.Model):
    """密钥引用：name 即环境变量名（如 OPENAI_API_KEY）。"""

    name = models.CharField(max_length=120, unique=True)
    provider = models.CharField(max_length=60, blank=True, default="")
    description = models.CharField(max_length=200, blank=True, default="")
    rotated_at = models.DateTimeField(null=True, blank=True)
    last_verified_at = models.DateTimeField(null=True, blank=True)
    last_verified_ok = models.BooleanField(default=False)
    revoked = models.BooleanField(default=False)
    revoked_reason = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"secret:{self.name}{' (revoked)' if self.revoked else ''}"

    def rotate(self) -> None:
        self.rotated_at = timezone.now()
        self.revoked = False
        self.revoked_reason = ""
        self.save(update_fields=["rotated_at", "revoked", "revoked_reason", "updated_at"])

    def revoke(self, reason: str = "") -> None:
        self.revoked = True
        self.revoked_reason = reason[:200]
        self.save(update_fields=["revoked", "revoked_reason", "updated_at"])
