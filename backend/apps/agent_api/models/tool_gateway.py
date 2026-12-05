"""B-114/T015: 工具网关账本（FR-008/D06）——审批指纹与动作幂等。

- ToolApproval：人工审批记录。指纹 = sha256(tool_name + 规范化参数 JSON)——
  执行时重新计算指纹比对，内容变化（B-055 语义）旧审批即失效。
- ToolInvocation：动作幂等账本。request_id 相同 → 返回原结果，副作用不重复。
"""

from django.db import models
from django.utils import timezone


class ToolApproval(models.Model):
    tool_name = models.CharField(max_length=80)
    params_fingerprint = models.CharField(max_length=64)
    approved_by = models.CharField(max_length=80, blank=True, default="")
    approved_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()  # 审批有效期（冻结 15 分钟）

    class Meta:
        ordering = ["-approved_at"]
        indexes = [models.Index(fields=["tool_name", "params_fingerprint"], name="tool_approval_fp_idx")]


class ToolInvocation(models.Model):
    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    tool_name = models.CharField(max_length=80)
    params_fingerprint = models.CharField(max_length=64, db_index=True)
    request_id = models.CharField(max_length=64, db_index=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.RUNNING)
    result_digest = models.CharField(max_length=64, blank=True, default="")  # 结果摘要哈希（不存大结果）
    error_code = models.CharField(max_length=80, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["request_id"], name="unique_tool_invocation_request"),
        ]
