"""B-112/T019: Prompt 版本化测试——注册/激活/灰度/回退/幂等。"""

from django.test import TestCase

from apps.agent_api.models import PromptArtifact
from apps.agent_api.services.prompt_registry import (
    activate_prompt,
    register_prompt,
    resolve_prompt,
    rollback_prompt,
    _stable_bucket,
)

BODY_V1 = "你是博客检索智能体。v1"
BODY_V2 = "你是博客检索智能体。v2 更严谨"


class PromptRegistryTests(TestCase):
    def test_register_and_activate(self):
        register_prompt("blog-answer", BODY_V1)
        activate_prompt("blog-answer", 1)
        resolved = resolve_prompt("blog-answer")
        self.assertEqual(resolved.body, BODY_V1)
        self.assertEqual(resolved.status, "current")

    def test_register_idempotent_same_body(self):
        a = register_prompt("blog-answer", BODY_V1)
        b = register_prompt("blog-answer", BODY_V1)
        self.assertEqual(a.pk, b.pk)
        self.assertEqual(PromptArtifact.objects.filter(name="blog-answer").count(), 1)

    def test_new_body_creates_candidate(self):
        register_prompt("blog-answer", BODY_V1)
        activate_prompt("blog-answer", 1)
        candidate = register_prompt("blog-answer", BODY_V2)
        self.assertEqual(candidate.version, 2)
        self.assertEqual(candidate.status, "candidate")
        # 灰度关闭 → 仍拿 v1
        self.assertEqual(resolve_prompt("blog-answer").body, BODY_V1)

    def test_stable_gray_rollout(self):
        register_prompt("blog-answer", BODY_V1)
        activate_prompt("blog-answer", 1)
        register_prompt("blog-answer", BODY_V2)
        bucket = _stable_bucket("visitor-42")
        hit_candidate = resolve_prompt("blog-answer", group="visitor-42", candidate_rollout=100).body == BODY_V2
        self.assertEqual(hit_candidate, True)  # rollout=100 全量
        group_bucket = _stable_bucket("visitor-42")
        v2_or_v1 = resolve_prompt("blog-answer", group="visitor-42", candidate_rollout=(group_bucket + 1)).body
        self.assertEqual(v2_or_v1, BODY_V2)  # 桶号 < rollout → candidate
        below = resolve_prompt("blog-answer", group="visitor-42", candidate_rollout=group_bucket).body
        self.assertEqual(below, BODY_V1)  # 桶号 ≥ rollout → current（稳定分组）

    def test_activate_retires_old_current(self):
        register_prompt("blog-answer", BODY_V1)
        activate_prompt("blog-answer", 1)
        register_prompt("blog-answer", BODY_V2)
        activate_prompt("blog-answer", 2)
        statuses = {a.version: a.status for a in PromptArtifact.objects.filter(name="blog-answer")}
        self.assertEqual(statuses[1], "retired")
        self.assertEqual(statuses[2], "current")

    def test_rollback(self):
        register_prompt("blog-answer", BODY_V1)
        activate_prompt("blog-answer", 1)
        register_prompt("blog-answer", BODY_V2)
        activate_prompt("blog-answer", 2)
        rolled = rollback_prompt("blog-answer")
        self.assertEqual(rolled.version, 1)
        self.assertEqual(resolve_prompt("blog-answer").body, BODY_V1)

    def test_resolve_unregistered_returns_none(self):
        self.assertIsNone(resolve_prompt("never-registered"))


if __name__ == "__main__":
    import unittest
    unittest.main(module="apps.agent_api.tests.test_prompt_registry", argv=["x", "-v", 2], exit=False)
