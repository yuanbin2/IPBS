"""B-118/T024: 真实 broker/worker 的长任务与 ingest 代际验证（FR-012/A012）。

六场景（真库 + 真 worker 环境）：
  S1 幂等提交（断线重查同键返回原任务）
  S2 双 worker 抢租约（真库线程并发 → epoch 递增，只有一个成功）
  S3 旧执行者提交拒绝（fencing：接管后旧 epoch 提交被拒）
  S4 孤儿恢复（租约过期回队列，断线≠取消）
  S5 协作取消（RUNNING 置标记，finish 边界以取消为准）
  S6 ingest outbox 健康：已完成 ingestion 代际一致性（active==desired 的文档占比）
"""

import json
import threading
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.agent_api.models import Document, LongTask
from apps.agent_api.services.long_tasks import (
    claim_lease,
    finish_task,
    recover_orphans,
    request_cancel,
    submit_task,
)


class Command(BaseCommand):
    help = "T024 real-broker long-task & ingest-generation verification"

    def handle(self, *args, **options):
        results = {}
        results["S1_submit_idempotent"] = self._s1()
        results["S2_lease_race"] = self._s2()
        results["S3_stale_worker_rejected"] = self._s3()
        results["S4_orphan_recovery"] = self._s4()
        results["S5_collaborative_cancel"] = self._s5()
        results["S6_ingest_generation_health"] = self._s6()
        self.stdout.write(json.dumps(results, ensure_ascii=False, indent=1))
        failed = [k for k, v in results.items() if not v["pass"]]
        self.stdout.write("T024-RESULT: " + ("ALL-PASS" if not failed else f"FAILED {failed}"))

    def _s1(self) -> dict:
        task, created = submit_task("t024-demo", {"n": 1}, idempotency_key="t024-key-1")
        task2, created2 = submit_task("t024-demo", {"n": 1}, idempotency_key="t024-key-1")
        ok = created and not created2 and task.pk == task2.pk
        return {"pass": ok, "created": created, "recreated": created2}

    def _s2(self) -> dict:
        task, _ = submit_task("t024-demo", {}, idempotency_key="t024-key-2")
        epochs = []
        lock = threading.Lock()

        def worker(i):
            claimed, epoch = claim_lease(task.pk, f"worker-{i}")
            if claimed is not None:
                with lock:
                    epochs.append(epoch)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        # 三个 worker 只有一个抢到（QUEUED 只放行一次）
        ok = len(epochs) == 1 and epochs == [1]
        return {"pass": ok, "winning_epochs": epochs, "workers": 3}

    def _s3(self) -> dict:
        task, _ = submit_task("t024-demo", {}, idempotency_key="t024-key-3")
        _, epoch_a = claim_lease(task.pk, "worker-a")
        LongTask.objects.filter(pk=task.pk).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
        _, epoch_b = claim_lease(task.pk, "worker-b")
        rejected = finish_task(task.pk, "worker-a", epoch_a, success=True)
        accepted = finish_task(task.pk, "worker-b", epoch_b, success=True)
        ok = (not rejected) and accepted and epoch_b == epoch_a + 1
        return {"pass": ok, "old_rejected": not rejected, "new_accepted": accepted}

    def _s4(self) -> dict:
        task, _ = submit_task("t024-demo", {}, idempotency_key="t024-key-4")
        claim_lease(task.pk, "worker-gone")
        LongTask.objects.filter(pk=task.pk).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
        recovered = recover_orphans()
        task.refresh_from_db()
        ok = task.status == "queued" and recovered >= 1
        return {"pass": ok, "status": task.status, "recovered": recovered}

    def _s5(self) -> dict:
        task, _ = submit_task("t024-demo", {}, idempotency_key="t024-key-5")
        _, epoch = claim_lease(task.pk, "worker-a")
        request_cancel(task.pk)
        finish_task(task.pk, "worker-a", epoch, success=True)
        task.refresh_from_db()
        return {"pass": task.status == "cancelled", "status": task.status}

    def _s6(self) -> dict:
        total = Document.objects.count()
        consistent = Document.objects.filter(
            active_ingestion_generation__gte=1,
            active_ingestion_generation=models_f("desired_ingestion_generation"),
        ).count()
        ready_ratio = consistent / max(total, 1)
        return {"pass": ready_ratio >= 0.95, "documents": total, "generation_consistent": consistent, "ratio": round(ready_ratio, 3)}


def models_f(field_name):
    from django.db.models import F

    return F(field_name)
