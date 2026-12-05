"""B-108/T021: 预算原子预留/结算/释放/过期 确定性测试。"""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.agent_api.models import BudgetAccount, BudgetReservation
from apps.agent_api.services.budget import (
    expire_stale_reservations,
    release_budget,
    remaining_allowance,
    reserve_budget,
    settle_budget,
)


class BudgetTests(TestCase):
    def _account(self, limit=1000):
        return BudgetAccount.objects.create(workspace_key="t021", daily_token_limit=limit)

    def test_reserve_and_settle(self):
        self._account(limit=1000)
        res = reserve_budget("t021", "test", 400)
        self.assertIsNotNone(res)
        self.assertEqual(BudgetAccount.objects.get(workspace_key="t021").tokens_used_today, 400)
        settle_budget(res, 500)  # 实际超预估 100
        self.assertEqual(BudgetAccount.objects.get(workspace_key="t021").tokens_used_today, 500)
        res.refresh_from_db()
        self.assertEqual(res.status, "settled")

    def test_limit_denied(self):
        self._account(limit=100)
        res = reserve_budget("t021", "test", 400)
        self.assertIsNone(res)  # 超限原子拒绝，不穿透
        self.assertEqual(BudgetAccount.objects.get(workspace_key="t021").tokens_used_today, 0)

    def test_day_window_reset(self):
        account = self._account(limit=500)
        BudgetAccount.objects.filter(pk=account.pk).update(
            tokens_used_today=450, day_stamp=timezone.localdate() - timedelta(days=1)
        )
        res = reserve_budget("t021", "test", 400)
        self.assertIsNotNone(res)  # 昨日用量清零，今日可用 500

    def test_request_id_idempotent(self):
        self._account(limit=1000)
        a = reserve_budget("t021", "test", 100, request_id="req-1")
        b = reserve_budget("t021", "test", 100, request_id="req-1")
        self.assertEqual(a.pk, b.pk)  # 同键返回原预留
        self.assertEqual(BudgetAccount.objects.get(workspace_key="t021").tokens_used_today, 100)

    def test_release_partial_consumption(self):
        self._account(limit=1000)
        res = reserve_budget("t021", "test", 300)
        release_budget(res, consumed_estimate=100)  # 保守确认 100 已消耗
        self.assertEqual(BudgetAccount.objects.get(workspace_key="t021").tokens_used_today, 100)
        res.refresh_from_db()
        self.assertEqual(res.status, "released")

    def test_expire_stale(self):
        self._account(limit=1000)
        res = reserve_budget("t021", "test", 200)
        BudgetReservation.objects.filter(pk=res.pk).update(
            created_at=timezone.now() - timedelta(minutes=30)
        )
        reclaimed = expire_stale_reservations(minutes=10)
        self.assertEqual(reclaimed, 1)
        self.assertEqual(BudgetAccount.objects.get(workspace_key="t021").tokens_used_today, 100)

    def test_remaining_allowance(self):
        self._account(limit=800)
        reserve_budget("t021", "test", 300)
        self.assertEqual(remaining_allowance("t021"), 500)


if __name__ == "__main__":
    import unittest
    unittest.main(module="apps.agent_api.tests.test_budget", argv=["x", "-v", 2], exit=False)
