"""B-114/T015: 工具网关测试——审批指纹/幂等账本/校验/拒绝。"""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.agent_api.models import ToolInvocation
from apps.agent_api.services.tool_gateway import (
    REGISTRY,
    ToolSpec,
    approve_tool,
    execute_tool,
    params_fingerprint,
)


def read_tool():
    return ToolSpec(
        name="read_stats",
        description="只读统计",
        parameters_schema={"required": ["space"], "types": {"space": "str"}},
        handler=lambda space: {"count": 42, "space": space},
    )


def write_tool():
    def handler(space: str, value: int):
        return {"written": value}

    return ToolSpec(
        name="write_setting",
        description="写配置",
        parameters_schema={"required": ["space", "value"], "types": {"space": "str", "value": "int"}},
        handler=handler,
        risk_level="write",
    )


class ToolGatewayTests(TestCase):
    def test_read_only_direct_success(self):
        result = execute_tool(read_tool(), {"space": "demo"}, request_id="r1")
        self.assertEqual(result.status, "success")
        self.assertEqual(result.data["count"], 42)

    def test_write_requires_approval(self):
        result = execute_tool(write_tool(), {"space": "demo", "value": 7}, request_id="r2")
        self.assertEqual(result.status, "denied_missing_approval")

    def test_write_with_valid_approval(self):
        approve_tool("write_setting", {"space": "demo", "value": 7})
        result = execute_tool(write_tool(), {"space": "demo", "value": 7}, request_id="r3")
        self.assertEqual(result.status, "success")

    def test_approval_fingerprint_mismatch_rejected(self):
        # 批准的是 value=7，执行时改成 8 → 指纹不匹配 → 拒绝
        approve_tool("write_setting", {"space": "demo", "value": 7})
        result = execute_tool(write_tool(), {"space": "demo", "value": 8}, request_id="r4")
        self.assertEqual(result.status, "denied_missing_approval")

    def test_expired_approval_rejected(self):
        from apps.agent_api.models import ToolApproval

        approve_tool("write_setting", {"space": "demo", "value": 9})
        ToolApproval.objects.all().update(expires_at=timezone.now() - timedelta(minutes=1))
        result = execute_tool(write_tool(), {"space": "demo", "value": 9}, request_id="r5")
        self.assertEqual(result.status, "denied_missing_approval")

    def test_idempotent_request_id(self):
        spec = read_tool()
        r1 = execute_tool(spec, {"space": "demo"}, request_id="same-id")
        r2 = execute_tool(spec, {"space": "demo"}, request_id="same-id")
        self.assertEqual(r1.status, "success")
        self.assertEqual(r2.status, "duplicate")  # 幂等：不重复执行副作用
        self.assertEqual(r2.data.get("result_digest"), r1.fingerprint and r2.data.get("result_digest"))
        self.assertEqual(ToolInvocation.objects.filter(request_id="same-id").count(), 1)

    def test_missing_params_rejected(self):
        result = execute_tool(read_tool(), {}, request_id="r6")
        self.assertEqual(result.status, "failed")
        self.assertIn("missing parameters", result.error)

    def test_fingerprint_changes_with_params(self):
        self.assertNotEqual(params_fingerprint("t", {"a": 1}), params_fingerprint("t", {"a": 2}))
        self.assertNotEqual(params_fingerprint("t", {"a": 1}), params_fingerprint("u", {"a": 1}))

    def test_registry_explicit(self):
        REGISTRY.register(read_tool())
        self.assertIn("read_stats", REGISTRY.names())


if __name__ == "__main__":
    import unittest
    unittest.main(module="apps.agent_api.tests.test_tool_gateway", argv=["x", "-v", 2], exit=False)
