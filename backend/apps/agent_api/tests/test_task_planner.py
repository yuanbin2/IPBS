"""B-116/T013: 任务澄清与有界计划测试。"""

from django.test import TestCase

from apps.agent_api.services.task_planner import analyze_request, build_plan


class AnalyzeTests(TestCase):
    def test_summarize_without_doc_ref_needs_clarification(self):
        analysis = analyze_request("总结一下那篇文章")
        self.assertTrue(analysis.needs_clarification)
        self.assertIn("doc_ref", analysis.missing_slots)
        self.assertIn("请补充", analysis.clarification_question)

    def test_summarize_with_ref_no_clarification(self):
        analysis = analyze_request("总结一下那篇讲秒杀的文章")
        self.assertFalse(analysis.needs_clarification)

    def test_compare_missing_entities(self):
        analysis = analyze_request("对比一下这两个系统")
        self.assertTrue(analysis.needs_clarification)

    def test_ambiguity_detected(self):
        analysis = analyze_request("单线程为什么这么快？")
        self.assertIn("未指明系统", analysis.ambiguity)

    def test_plain_qa_no_signal(self):
        analysis = analyze_request("Redis 的持久化机制有哪些？")
        self.assertFalse(analysis.needs_clarification)
        self.assertEqual(analysis.ambiguity, "")


class PlanTests(TestCase):
    def test_plan_within_bounds(self):
        plan, reason = build_plan("summarize_article", [
            ("search_knowledge_base", {"q": "秒杀"}),
            ("read_blog_article", {"slug": "4680"}),
        ])
        self.assertEqual(reason, "")
        self.assertEqual(len(plan.steps), 2)

    def test_plan_exceeds_max_steps_rejected(self):
        steps = [("search_knowledge_base", {"q": i}) for i in range(6)]
        plan, reason = build_plan("qa", steps)
        self.assertIsNone(plan)
        self.assertIn("max steps", reason)

    def test_plan_tool_not_whitelisted_rejected(self):
        plan, reason = build_plan("qa", [("delete_all_articles", {})])
        self.assertIsNone(plan)
        self.assertIn("cannot", reason.replace("不能扩权", "cannot"))  # 扩权拒绝

    def test_plan_whitelisted_tools_accepted(self):
        plan, reason = build_plan("qa", [
            ("search_knowledge_base", {"q": "x"}),
            ("sql_readonly", {"sql": "SELECT 1"}),
        ])
        self.assertEqual(reason, "")
        self.assertEqual(len(plan.steps), 2)


if __name__ == "__main__":
    import unittest
    unittest.main(module="apps.agent_api.tests.test_task_planner", argv=["x", "-v", 2], exit=False)
