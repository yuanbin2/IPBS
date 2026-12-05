"""B-115/T023: 长任务执行器测试——幂等/fencing/取消/孤儿恢复。"""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.agent_api.models import LongTask
from apps.agent_api.services.long_tasks import (
    check_cancel,
    claim_lease,
    finish_task,
    recover_orphans,
    request_cancel,
    submit_task,
)


class LongTaskTests(TestCase):
    def test_submit_idempotent(self):
        a, created_a = submit_task("summarize", {"doc": 1}, "key-1")
        b, created_b = submit_task("summarize", {"doc": 1}, "key-1")
        self.assertTrue(created_a)
        self.assertFalse(created_b)
        self.assertEqual(a.pk, b.pk)  # 断线重查不重复运行

    def test_claim_and_finish(self):
        task, _ = submit_task("summarize", {}, "key-2")
        claimed, epoch = claim_lease(task.pk, "worker-a")
        self.assertIsNotNone(claimed)
        self.assertEqual(epoch, 1)
        ok = finish_task(task.pk, "worker-a", epoch, success=True, result={"out": 1})
        self.assertTrue(ok)
        task.refresh_from_db()
        self.assertEqual(task.status, "succeeded")

    def test_stale_worker_cannot_finish(self):
        # worker-a 拿到 epoch=1 → 租约过期 → worker-b 接管 epoch=2 → worker-a 提交被拒
        task, _ = submit_task("summarize", {}, "key-3")
        _, epoch_a = claim_lease(task.pk, "worker-a")
        LongTask.objects.filter(pk=task.pk).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
        _, epoch_b = claim_lease(task.pk, "worker-b")
        self.assertEqual(epoch_b, epoch_a + 1)
        ok = finish_task(task.pk, "worker-a", epoch_a, success=True)
        self.assertFalse(ok)  # 旧执行者不能提交（fencing 硬门槛）
        ok_b = finish_task(task.pk, "worker-b", epoch_b, success=True)
        self.assertTrue(ok_b)

    def test_recover_orphans(self):
        task, _ = submit_task("summarize", {}, "key-4")
        claim_lease(task.pk, "worker-a")
        LongTask.objects.filter(pk=task.pk).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
        recovered = recover_orphans()
        self.assertEqual(recovered, 1)
        task.refresh_from_db()
        self.assertEqual(task.status, "queued")  # worker 消失 → 回队列重投（断线≠取消）

    def test_cancel_queued_and_running(self):
        task, _ = submit_task("summarize", {}, "key-5")
        request_cancel(task.pk)
        task.refresh_from_db()
        self.assertEqual(task.status, "cancelled")  # QUEUED 直接取消
        task2, _ = submit_task("summarize", {}, "key-6")
        _, epoch = claim_lease(task2.pk, "worker-a")
        request_cancel(task2.pk)
        self.assertTrue(check_cancel(task2.pk))  # RUNNING 心跳检查到取消请求
        finish_task(task2.pk, "worker-a", epoch, success=True)
        task2.refresh_from_db()
        self.assertEqual(task2.status, "cancelled")  # finish 时以取消为准

    def test_max_attempts_stop_recovery(self):
        task, _ = submit_task("summarize", {}, "key-7")
        claim_lease(task.pk, "worker-a")
        LongTask.objects.filter(pk=task.pk).update(max_attempts=1, attempts=1, lease_expires_at=timezone.now() - timedelta(seconds=1))
        recovered = recover_orphans()  # attempts 已达上限 → 不回队列（不无限重投）
        self.assertEqual(recovered, 0)
        task.refresh_from_db()
        self.assertEqual(task.status, "running")  # 保持运行态（由运维介入/人工核对）


if __name__ == "__main__":
    import unittest
    unittest.main(module="apps.agent_api.tests.test_long_tasks", argv=["x", "-v", 2], exit=False)
