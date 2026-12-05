"""B-115/T023: 通用长任务执行器（FR-012/D07）。

- 幂等提交：idempotency_key 唯一——同键返回原任务（断线重查不重复运行，FR-012）。
- 租约 fencing：claim 原子抢占（QUEUED 或租约过期可接管）+ epoch 递增；
  finish/heartbeat 必须携带匹配 epoch——旧执行者不能提交（FR-012 验收原文）。
- 协作取消：cancel_requested 由 worker 在心跳/步骤边界检查。
- 孤儿恢复：租约过期的 RUNNING 回 QUEUED（attempts < max_attempts 时）。
- 断线不隐式等于取消（FR-012）：worker 消失只回队列重投，不标记取消。
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from ..models import LongTask

logger = logging.getLogger("long_tasks")

LEASE_TTL_SECONDS = 120


def submit_task(task_type: str, payload: dict, idempotency_key: str, *, workspace_key: str = "default-workspace") -> tuple[LongTask, bool]:
    """幂等提交。返回 (task, created)。同键返回原任务——不再产生新运行。"""
    with transaction.atomic():
        existing = LongTask.objects.filter(idempotency_key=idempotency_key).first()
        if existing is not None:
            return existing, False
        task = LongTask.objects.create(
            task_type=task_type, payload=payload,
            idempotency_key=idempotency_key[:64], workspace_key=workspace_key,
        )
        logger.info("longtask_submitted type=%s key=%s", task_type, idempotency_key[:40])
        return task, True


def claim_lease(task_id: int, worker_id: str, ttl_seconds: int = LEASE_TTL_SECONDS) -> tuple[LongTask | None, int]:
    """原子抢占租约。返回 (task, epoch)——epoch 用于 fencing（旧执行者提交被拒）。"""
    now = timezone.now()
    with transaction.atomic():
        task = LongTask.objects.select_for_update().get(pk=task_id)
        lease_valid = task.lease_expires_at and task.lease_expires_at > now
        claimable = (task.status == LongTask.Status.QUEUED or
                     (task.status == LongTask.Status.RUNNING and not lease_valid))
        if not claimable or task.attempts >= task.max_attempts or task.cancel_requested:
            return None, task.lease_epoch
        task.status = LongTask.Status.RUNNING
        task.worker_id = worker_id[:80]
        task.lease_expires_at = now + timedelta(seconds=ttl_seconds)
        task.lease_epoch += 1
        task.attempts += 1
        task.save(update_fields=["status", "worker_id", "lease_expires_at", "lease_epoch", "attempts", "updated_at"])
        return task, task.lease_epoch


def extend_lease(task_id: int, worker_id: str, epoch: int, ttl_seconds: int = LEASE_TTL_SECONDS) -> bool:
    """心跳续租。epoch 不匹配 = 已被接管 → False（调用方应立即停止）。"""
    now = timezone.now()
    updated = LongTask.objects.filter(
        pk=task_id, worker_id=worker_id, lease_epoch=epoch, status=LongTask.Status.RUNNING
    ).update(lease_expires_at=now + timedelta(seconds=ttl_seconds))
    return updated == 1


def finish_task(task_id: int, worker_id: str, epoch: int, *, success: bool, result: dict | None = None, error: str = "") -> bool:
    """提交结果。epoch 不匹配 → False（旧执行者不能提交——fencing 硬门槛）。"""
    with transaction.atomic():
        task = LongTask.objects.select_for_update().get(pk=task_id)
        if task.lease_epoch != epoch or task.worker_id != worker_id:
            logger.warning("longtask_stale_finish task=%s epoch=%s current=%s", task_id, epoch, task.lease_epoch)
            return False
        if task.cancel_requested:
            task.status = LongTask.Status.CANCELLED
        elif success:
            task.status = LongTask.Status.SUCCEEDED
            task.result = result
        else:
            task.status = LongTask.Status.FAILED
            task.error = error[:200]
        task.lease_expires_at = None
        task.save(update_fields=["status", "result", "error", "lease_expires_at", "updated_at"])
        return True


def request_cancel(task_id: int) -> bool:
    """请求取消：置标记（协作式）——QUEUED 直接取消，RUNNING 等 worker 边界处理。"""
    with transaction.atomic():
        task = LongTask.objects.select_for_update().get(pk=task_id)
        task.cancel_requested = True
        if task.status == LongTask.Status.QUEUED:
            task.status = LongTask.Status.CANCELLED
        task.save(update_fields=["cancel_requested", "status", "updated_at"])
        return True


def recover_orphans() -> int:
    """租约过期的 RUNNING 回 QUEUED（worker 消失 → 安全接管，断线≠取消）。"""
    now = timezone.now()
    recovered = LongTask.objects.filter(
        status=LongTask.Status.RUNNING, lease_expires_at__lt=now, attempts__lt=F_max()
    ).update(status=LongTask.Status.QUEUED, lease_expires_at=None, worker_id="")
    if recovered:
        logger.info("longtask_orphans_recovered count=%s", recovered)
    return recovered


def F_max():
    from django.db.models import F

    return F("max_attempts")


def check_cancel(task_id: int) -> bool:
    """worker 心跳边界调用：返回是否应停止。"""
    return LongTask.objects.filter(pk=task_id, cancel_requested=True).exists()
