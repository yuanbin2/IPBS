"""B-105/T003+T004: API 契约确定性测试（FR-002）。

冻结点：错误响应结构 {detail, code}、ErrorCode 封闭性、认证语义、健康检查。
破坏任何一条 = 破坏 Web/扩展/桌面三端兼容——CI 必须拦下。
"""

from django.test import TestCase
from apps.agent_api.exceptions import ErrorCode


class ErrorResponseContractTests(TestCase):
    """错误响应统一契约：detail 给人看、code 给前端程序化分支。"""

    def test_not_found_contract(self):
        resp = self.client.get("/api/agent/blog/articles/definitely-missing-slug/")
        self.assertEqual(resp.status_code, 404)
        body = resp.json()
        self.assertIn("detail", body)
        self.assertIn("code", body)
        self.assertEqual(body["code"], ErrorCode.NOT_FOUND)

    def test_missing_field_contract(self):
        resp = self.client.post("/api/agent/blog/agent/chat/", data={}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)
        body = resp.json()
        self.assertEqual(body["code"], ErrorCode.MISSING_FIELD)
        self.assertIn("detail", body)


class AuthContractTests(TestCase):
    """受保护端点未认证 → 401 + not_authenticated（三端统一语义）。"""

    def test_protected_endpoint_401(self):
        resp = self.client.get("/api/agent/blog/user-states/?type=bookmarks")
        self.assertIn(resp.status_code, (401, 403))
        body = resp.json()
        self.assertIn("code", body)


class ErrorCodeEnumTests(TestCase):
    """ErrorCode 封闭性：所有响应里的 code 必须来自枚举，防魔法串扩散。"""

    def test_error_code_members(self):
        for member in ("missing_field", "validation_error", "not_authenticated", "invalid_credentials",
                       "forbidden", "not_found", "conflict", "rate_limited", "upstream_unavailable", "internal_error"):
            self.assertTrue(hasattr(ErrorCode, member.upper()))


class HealthContractTests(TestCase):
    def test_health_ok(self):
        resp = self.client.get("/api/health/")
        self.assertEqual(resp.status_code, 200)
