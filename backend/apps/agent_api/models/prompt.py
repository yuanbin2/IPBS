"""B-112/T019: Prompt 版本化（FR-010/D08）。

PromptArtifact：不可变版本记录（candidate/current/retired），每版本携带
来源摘要（代码内指纹）与参数校验规则。激活指针唯一（per name 的 current），
回退=激活旧版本。灰度分组由服务层稳定哈希实现，不在模型层。
"""

from django.db import models
from django.utils import timezone


class PromptArtifact(models.Model):
    class Status(models.TextChoices):
        CANDIDATE = "candidate", "Candidate"
        CURRENT = "current", "Current"
        RETIRED = "retired", "Retired"

    name = models.CharField(max_length=80, db_index=True)  # prompt 标识（如 blog-answer）
    version = models.PositiveIntegerField(default=1)
    body = models.TextField()  # system 模板文本（不可变）
    required_variables = models.JSONField(default=list)  # 模板必填变量，如 ["question", "source_context"]
    source_digest = models.CharField(max_length=64, blank=True, default="")  # 来源摘要：对应代码文件的 sha256 前 16 位
    notes = models.CharField(max_length=200, blank=True, default="")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.CANDIDATE)
    activated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "-version"]
        constraints = [
            models.UniqueConstraint(fields=["name", "version"], name="unique_prompt_name_version"),
        ]

    def __str__(self) -> str:
        return f"{self.name} v{self.version} ({self.status})"
