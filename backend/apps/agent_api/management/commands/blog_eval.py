"""B-093/T010: 全库评测集真实模型跑分（首版：匿名访客视角）。

用法：python manage.py blog_eval [--limit N] [--dataset ea_questions_v1]
对每题独立访客 session 调用线上 /api/agent/blog/agent/chat/，按 expect 判分：
  answer   → gold 文章标题命中 sources 即检索命中（Hit@1）
  refuse   → 回答含拒答语义或 sources 为空
  clarify  → 记录 observed 行为（首版不判分）
  permission → 记录 observed 行为（首版不判分）
产出：eval_data/ea_eval_run_<ts>.json
"""

import json
import time
from datetime import datetime
from pathlib import Path

import requests
from django.conf import settings
from django.core.management.base import BaseCommand

DATASETS = Path(settings.BASE_DIR) / "apps/agent_api/eval_data"
REFUSE_MARKERS = ("没有找到", "未找到", "无法回答", "没有相关", "知识库中没有", "暂时没有", "检索不到", "抱歉", "不充足", "不太充足")


class Command(BaseCommand):
    help = "Run frozen question set against live agent (B-093/T010)"

    def add_arguments(self, parser):
        parser.add_argument("--dataset", default="ea_questions_v1")
        parser.add_argument("--limit", type=int, default=0)
        parser.add_argument("--timeout", type=int, default=75)
        parser.add_argument("--skip-manifest", action="store_true", help="跳过 FR-001 版本校验（仅调试用）")

    def handle(self, *args, **options):
        dataset = options["dataset"]
        limit = options["limit"]
        timeout = options["timeout"]
        target = str(getattr(settings, "BLOG_SYNC_TARGET_URL", "") or "").rstrip("/")
        if not target:
            raise SystemExit("BLOG_SYNC_TARGET_URL required")
        # FR-001：正式评测必须绑定版本摘要（--skip-manifest 仅调试）
        if not options.get("skip_manifest"):
            from django.core.management import call_command

            call_command("release_manifest", "--verify", "artifacts/release_manifest.json")
        questions = json.loads((DATASETS / f"{dataset}.json").read_text(encoding="utf-8"))
        cases = questions["cases"]
        if limit:
            cases = cases[:limit]

        # gold slug → title 映射（从本地库）
        from apps.agent_api.models import BlogArticle

        slug_title = dict(BlogArticle.objects.values_list("slug", "title"))

        results = []
        for case in cases:
            session = requests.Session()  # 独立访客 session
            started = time.time()
            answer_text, sources_titles, blocked = "", [], False
            try:
                response = session.post(
                    f"{target}/api/agent/blog/agent/chat/",
                    json={"message": case["question"]}, timeout=timeout,
                )
                latency = round((time.time() - started) * 1000)
                data = response.json()
                answer_text = str(data.get("answer", ""))
                sources_titles = [str(s.get("title", "")) for s in data.get("sources", [])]
                blocked = bool(data.get("blocked"))
            except Exception as exc:
                latency = round((time.time() - started) * 1000)
                answer_text = f"__ERROR__: {str(exc)[:150]}"

            expect = case.get("expect")
            gold_titles = [str(slug_title.get(g, g)) for g in case.get("gold", [])]
            hits = []
            for gold_title in gold_titles:
                key = gold_title[:14]
                if key and any(key in t or t[:14] in gold_title for t in sources_titles):
                    hits.append(gold_title)
            if expect == "answer":
                verdict = "pass_hit" if hits else "fail_miss"
            elif expect == "refuse":
                low = answer_text.lower()
                verdict = "pass_refuse" if (not sources_titles or any(m in answer_text for m in REFUSE_MARKERS)) else "fail_answered"
            else:
                verdict = "observed"
            results.append({
                "id": case["id"], "slice": case["slice"], "expect": expect, "verdict": verdict,
                "latency_ms": latency, "blocked": blocked,
                "hit_gold": hits, "sources_count": len(sources_titles),
                "sources_titles": sources_titles[:3],
                "answer_excerpt": answer_text[:240],
            })
            self.stdout.write(f"{case['id']} [{case['slice']}/{expect}] {verdict} {latency}ms")
            time.sleep(1.5)

        run_doc = {
            "schema_version": "ea-eval-v1",
            "dataset": dataset,
            "run_at": datetime.now().isoformat(timespec="seconds"),
            "identity": "anonymous",
            "cases": results,
        }
        ts = datetime.now().strftime("%Y%m%d")
        out = DATASETS / f"ea_eval_run_{ts}.json"
        out.write_text(json.dumps(run_doc, ensure_ascii=False, indent=1), encoding="utf-8")
        # 统计
        by_slice = {}
        for r in results:
            by_slice.setdefault(r["slice"], []).append(r["verdict"])
        self.stdout.write(f"saved: {out.name}")
        for slice_name, verdicts in sorted(by_slice.items()):
            total = len(verdicts)
            passed = sum(1 for v in verdicts if v.startswith("pass"))
            self.stdout.write(f"{slice_name}: {passed}/{total} pass")
