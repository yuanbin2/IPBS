"""B-103/T002: 发布版本摘要（FR-001/D08）。

用法：
  python manage.py release_manifest --out artifacts/release_manifest.json
      采集 git commit/dirty、Prompt 指纹、评测集指纹、关键依赖 → 写 manifest。
  python manage.py release_manifest --verify artifacts/release_manifest.json
      校验当前工作区是否与 manifest 一致（不一致/缺文件 → 退出码 1，阻断正式评测）。

正式评测（blog_eval）默认先走 --verify，保证跑分结果永远绑定明确版本。
"""

import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

PROMPT_FILES = [
    "apps/agent_api/services/blog_agent.py",
    "apps/agent_api/services/writing_agent.py",
    "apps/agent_api/services/agent_supervisor.py",
]
EVAL_DATASETS = [
    "apps/agent_api/eval_data/ea_questions_v1.json",
    "apps/agent_api/eval_data/i001_questions_v1.json",
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _git(args: list[str]) -> str:
    result = subprocess.run(["git", *args], cwd=settings.BASE_DIR, capture_output=True, text=True)
    return result.stdout.strip()


class Command(BaseCommand):
    help = "Release manifest generator / verifier (B-103/T002, FR-001)"

    def add_arguments(self, parser):
        parser.add_argument("--out", default="artifacts/release_manifest.json")
        parser.add_argument("--verify", default=None, help="verify against this manifest and exit")

    def handle(self, *args, **options):
        if options.get("verify"):
            self._verify(Path(options["verify"]))
            return
        self._generate(Path(options["out"]))

    def _collect(self) -> dict:
        base = Path(settings.BASE_DIR)
        commit = _git(["rev-parse", "HEAD"]) or "unknown"
        dirty = [line for line in _git(["status", "--porcelain"]).splitlines() if line.strip()]
        prompts = {rel: _sha256(base / rel) for rel in PROMPT_FILES if (base / rel).exists()}
        datasets = {rel: _sha256(base / rel) for rel in EVAL_DATASETS if (base / rel).exists()}
        return {
            "schema_version": "release-manifest-v1",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "git_commit": commit,
            "git_dirty_count": len(dirty),
            "git_dirty_sample": dirty[:10],
            "prompts_sha": prompts,
            "datasets_sha": datasets,
        }

    def _generate(self, out_path: Path) -> None:
        manifest = self._collect()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        self.stdout.write(
            f"manifest written: {out_path} | commit={manifest['git_commit'][:10]} "
            f"dirty={manifest['git_dirty_count']} prompts={len(manifest['prompts_sha'])} datasets={len(manifest['datasets_sha'])}"
        )
        if manifest["git_dirty_count"]:
            self.stdout.write(self.style.WARNING("workspace is dirty — 正式评测要求干净工作区（先提交）"))

    def _verify(self, manifest_path: Path) -> None:
        if not manifest_path.exists():
            raise CommandError(f"FR-001 阻断：版本摘要缺失 {manifest_path}——先运行 release_manifest 生成")
        current = self._collect()
        recorded = json.loads(manifest_path.read_text(encoding="utf-8"))
        problems = []
        if recorded.get("git_commit") != current["git_commit"]:
            problems.append(f"git_commit 不一致：manifest={recorded.get('git_commit')[:10]} 当前={current['git_commit'][:10]}")
        for rel, sha in recorded.get("prompts_sha", {}).items():
            now = _sha256(Path(settings.BASE_DIR) / rel) if (Path(settings.BASE_DIR) / rel).exists() else "missing"
            if now != sha:
                problems.append(f"Prompt 变更未更新 manifest：{rel}")
        for rel, sha in recorded.get("datasets_sha", {}).items():
            now = _sha256(Path(settings.BASE_DIR) / rel) if (Path(settings.BASE_DIR) / rel).exists() else "missing"
            if now != sha:
                problems.append(f"评测集变更未更新 manifest：{rel}")
        if problems:
            self.stdout.write(self.style.ERROR("FR-001 阻断：版本不一致"))
            for item in problems:
                self.stdout.write(f"  - {item}")
            sys.exit(1)
        self.stdout.write(self.style.SUCCESS(f"manifest 校验通过：commit={current['git_commit'][:10]}"))
