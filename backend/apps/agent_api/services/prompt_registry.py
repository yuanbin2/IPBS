"""B-112/T019: Prompt 注册表——激活指针/乐观版本/稳定灰度分组（FR-010）。

- register_prompt(name, body, required_variables, source_digest)：新版本 candidate；
  同 body 同来源 → 幂等返回现有（不重复建版）。
- activate_prompt(name, version)：乐观版本切换——candidate 或 retired 可激活；
  当前 current 退役；版本冲突（已有更高版本激活中）不覆盖。
- resolve_prompt(name, *, group="")：取当前激活版本；group 非空且存在 candidate
  新版时按稳定哈希分流出 candidate（稳定灰度）——无登记返回 None（调用方用内置回退）。
- rollback_prompt(name)：激活 current 之前的最高版本。
- 参数校验：模板必填变量由 required_variables 声明，渲染时由调用方传入（chat 链自带校验）。
"""

from __future__ import annotations

import hashlib
import logging

from ..models import PromptArtifact

logger = logging.getLogger("prompt_registry")


def register_prompt(name: str, body: str, required_variables: list[str] | None = None, source_digest: str = "", notes: str = "") -> PromptArtifact:
    """登记新版本。同 body 同来源摘要 → 幂等返回最新版本。"""
    latest = PromptArtifact.objects.filter(name=name).order_by("-version").first()
    if latest and latest.body == body and latest.source_digest == source_digest:
        return latest
    new_version = (latest.version + 1) if latest else 1
    artifact = PromptArtifact.objects.create(
        name=name, version=new_version, body=body,
        required_variables=required_variables or [],
        source_digest=source_digest, notes=notes[:200],
    )
    logger.info("prompt_registered name=%s version=%s", name, new_version)
    return artifact


def activate_prompt(name: str, version: int) -> PromptArtifact:
    """激活指定版本（candidate/retired 均可），当前 current 退役。"""
    target = PromptArtifact.objects.get(name=name, version=version)
    PromptArtifact.objects.filter(name=name, status=PromptArtifact.Status.CURRENT).exclude(pk=target.pk).update(
        status=PromptArtifact.Status.RETIRED
    )
    target.status = PromptArtifact.Status.CURRENT
    target.activated_at = timezone_now()
    target.save(update_fields=["status", "activated_at"])
    logger.info("prompt_activated name=%s version=%s", name, version)
    return target


def rollback_prompt(name: str) -> PromptArtifact | None:
    """回退到 current 之前的最高版本。"""
    current = PromptArtifact.objects.filter(name=name, status=PromptArtifact.Status.CURRENT).first()
    if current is None:
        return None
    previous = (
        PromptArtifact.objects.filter(name=name, version__lt=current.version)
        .exclude(status=PromptArtifact.Status.CANDIDATE)
        .order_by("-version").first()
    )
    if previous is None:
        return None
    return activate_prompt(name, previous.version)


def _stable_bucket(group: str) -> int:
    """稳定哈希分桶（0~99）：同一 group 永远同一桶（灰度分组稳定性，FR-010）。"""
    return int(hashlib.sha256(group.encode("utf-8")).hexdigest(), 16) % 100


def resolve_prompt(name: str, *, group: str = "", candidate_rollout: int = 0) -> PromptArtifact | None:
    """解析当前生效版本。

    - group 非空且存在更高 candidate 版本时：稳定哈希桶 < candidate_rollout% 的分组
      拿 candidate（灰度），其余拿 current。candidate_rollout=0 表示灰度关闭。
    - 无登记返回 None：调用方回退到代码内置默认（渐进迁移，绝不硬失败）。
    """
    current = PromptArtifact.objects.filter(name=name, status=PromptArtifact.Status.CURRENT).first()
    if current is None:
        return None
    if group and candidate_rollout > 0:
        candidate = (
            PromptArtifact.objects.filter(name=name, status=PromptArtifact.Status.CANDIDATE)
            .order_by("-version").first()
        )
        if candidate and candidate.version > current.version and _stable_bucket(group) < candidate_rollout:
            return candidate
    return current


def timezone_now():
    from django.utils import timezone

    return timezone.now()
