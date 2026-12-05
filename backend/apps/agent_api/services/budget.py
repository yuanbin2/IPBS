"""B-108/T021: 预算行为层——原子预留/结算/释放/过期回收（FR-011）。

- 原子性：F 表达式条件 update（day 重置 + 限额校验一次完成），SQLite/PG 通用。
- request_id 幂等：同键返回原预留，重复请求不重复占用。
- 失败/取消：release 释放预留但保留记录（失败仍记录调用，FR-011）。
- 过期回收：expire_stale_reservations 回收超时未结算的预留（防泄漏）。
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from ..models import BudgetAccount, BudgetReservation

logger = logging.getLogger("budget")

RESERVATION_TTL_MINUTES = 10  # 冻结：预留超时回收窗口


def _ensure_account(workspace_key: str) -> BudgetAccount:
    account, _ = BudgetAccount.objects.get_or_create(workspace_key=workspace_key)
    return account


def reserve_budget(
    workspace_key: str,
    purpose: str,
    estimated_tokens: int,
    *,
    model_name: str = "",
    request_id: str = "",
) -> BudgetReservation | None:
    """原子预留。超限/并发穿透返回 None（调用方拒绝该次调用）。"""
    estimated_tokens = max(int(estimated_tokens), 1)
    now = timezone.now()
    today = timezone.localdate()
    with transaction.atomic():
        # request_id 幂等：同键同参返回原预留
        if request_id:
            existing = BudgetReservation.objects.filter(
                request_id=request_id, purpose=purpose, status=BudgetReservation.Status.RESERVED
            ).first()
            if existing:
                return existing
        _ensure_account(workspace_key)
        # 日窗重置（原子）：跨天账户先清零
        BudgetAccount.objects.filter(workspace_key=workspace_key).exclude(day_stamp=today).update(
            tokens_used_today=0, day_stamp=today
        )
        # 限额原子校验：仅当「今日用量 + 预留 ≤ 限额」时更新（F 表达式并发安全）
        updated = BudgetAccount.objects.filter(workspace_key=workspace_key).filter(
            tokens_used_today__lte=F("daily_token_limit") - estimated_tokens
        ).update(tokens_used_today=F("tokens_used_today") + estimated_tokens)
        if not updated:
            logger.warning("budget_denied workspace=%s purpose=%s estimated=%s", workspace_key, purpose, estimated_tokens)
            return None
        return BudgetReservation.objects.create(
            account_id=BudgetAccount.objects.get(workspace_key=workspace_key).id,
            purpose=purpose,
            model_name=model_name[:80],
            request_id=request_id[:64],
            estimated_tokens=estimated_tokens,
        )


def settle_budget(reservation: BudgetReservation, actual_tokens: int) -> None:
    """结算：以实际用量校正预留差额（差额记回账户）。"""
    actual_tokens = max(int(actual_tokens), 0)
    with transaction.atomic():
        if reservation.status == BudgetReservation.Status.SETTLED:
            return  # 幂等
        delta = actual_tokens - reservation.estimated_tokens
        account = reservation.account
        if delta > 0:
            BudgetAccount.objects.filter(pk=account.pk).update(tokens_used_today=F("tokens_used_today") + delta)
        elif delta < 0:
            BudgetAccount.objects.filter(pk=account.pk).update(tokens_used_today=F("tokens_used_today") + delta)
        reservation.status = BudgetReservation.Status.SETTLED
        reservation.actual_tokens = actual_tokens
        reservation.settled_at = timezone.now()
        reservation.save(update_fields=["status", "actual_tokens", "settled_at"])


def release_budget(reservation: BudgetReservation, consumed_estimate: int | None = None) -> None:
    """释放预留（失败/取消）。consumed_estimate>0 时按保守估计记账（上游可能已部分消耗）。"""
    with transaction.atomic():
        if reservation.status != BudgetReservation.Status.RESERVED:
            return
        consumed = reservation.estimated_tokens if consumed_estimate is None else max(int(consumed_estimate), 0)
        # 释放预留：把预留额度从「今日占用」里退回；已确认消耗的部分重新记入
        BudgetAccount.objects.filter(pk=reservation.account.pk).update(
            tokens_used_today=F("tokens_used_today") - reservation.estimated_tokens + consumed
        )
        reservation.status = BudgetReservation.Status.RELEASED
        reservation.actual_tokens = consumed
        reservation.settled_at = timezone.now()
        reservation.save(update_fields=["status", "actual_tokens", "settled_at"])
        logger.info("budget_released purpose=%s consumed_estimate=%s", reservation.purpose, consumed)


def expire_stale_reservations(minutes: int = RESERVATION_TTL_MINUTES) -> int:
    """超时未结算的预留回收（防泄漏）。返回回收数量。"""
    cutoff = timezone.now() - timedelta(minutes=minutes)
    stale = BudgetReservation.objects.filter(status=BudgetReservation.Status.RESERVED, created_at__lt=cutoff)
    count = 0
    for reservation in stale[:200]:
        release_budget(reservation, consumed_estimate=reservation.estimated_tokens // 2)  # 保守半额记账
        count += 1
    return count


def remaining_allowance(workspace_key: str) -> int:
    account = _ensure_account(workspace_key)
    if account.day_stamp < timezone.localdate():
        return account.daily_token_limit
    return max(account.daily_token_limit - account.tokens_used_today, 0)
