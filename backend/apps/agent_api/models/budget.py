"""B-108/T021: 预算账户与预留（FR-011/D02）。

预算语义：
- 账户按 workspace_key 划分，日窗（date stamp）自动重置。
- 预留原子性：F 表达式条件 update（SQLite/PostgreSQL 通用），超限返回 None 不穿透。
- 结算以实际用量替换预留差额；失败/取消释放但保留记录（失败仍记录调用，FR-011）。
- request_id 幂等：同键同参返回原预留，不产生新占用。
"""

from django.db import models
from django.utils import timezone

from .constants import DEFAULT_WORKSPACE_KEY


class BudgetAccount(models.Model):
    workspace_key = models.CharField(max_length=80, unique=True, default=DEFAULT_WORKSPACE_KEY)
    daily_token_limit = models.PositiveIntegerField(default=200_000)  # 冻结限额（T021）
    tokens_used_today = models.PositiveIntegerField(default=0)
    day_stamp = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"budget:{self.workspace_key}"


class BudgetReservation(models.Model):
    class Status(models.TextChoices):
        RESERVED = "reserved", "Reserved"
        SETTLED = "settled", "Settled"
        RELEASED = "released", "Released"

    account = models.ForeignKey(BudgetAccount, related_name="reservations", on_delete=models.CASCADE)
    purpose = models.CharField(max_length=80)
    model_name = models.CharField(max_length=80, blank=True, default="")
    request_id = models.CharField(max_length=64, blank=True, default="", db_index=True)
    estimated_tokens = models.PositiveIntegerField(default=0)
    actual_tokens = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RESERVED)
    created_at = models.DateTimeField(auto_now_add=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"reserve:{self.purpose}:{self.status}"
