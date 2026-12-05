"""B-110/T017: 密钥引用治理测试（解析/撤销/脱敏）。"""

import os

from django.test import TestCase

from apps.agent_api.models import SecretRef
from apps.agent_api.services.secrets import (
    SecretRevokedError,
    register_secret_ref,
    resolve_secret,
    revoke_secret,
    sanitize_text,
)


class SecretRefTests(TestCase):
    def setUp(self):
        os.environ["T017_TEST_KEY"] = "sk-real-secret-value-123456"
        register_secret_ref("T017_TEST_KEY", provider="openai", description="测试引用")

    def tearDown(self):
        os.environ.pop("T017_TEST_KEY", None)
        SecretRef.objects.all().delete()

    def test_register_idempotent_no_plaintext(self):
        ref = register_secret_ref("T017_TEST_KEY")
        self.assertEqual(SecretRef.objects.filter(name="T017_TEST_KEY").count(), 1)
        # DB 不落密钥明文（secret_ref 模式核心）
        raw = str(SecretRef.objects.get(name="T017_TEST_KEY").__dict__)
        self.assertNotIn("sk-real-secret-value", raw)

    def test_resolve_returns_env_value(self):
        self.assertEqual(resolve_secret("T017_TEST_KEY"), "sk-real-secret-value-123456")

    def test_revoked_ref_rejected(self):
        revoke_secret("T017_TEST_KEY", "key leaked")
        with self.assertRaises(SecretRevokedError):
            resolve_secret("T017_TEST_KEY")

    def test_rotate_reenables(self):
        revoke_secret("T017_TEST_KEY", "routine")
        ref = SecretRef.objects.get(name="T017_TEST_KEY")
        os.environ["T017_TEST_KEY"] = "sk-rotated-value-987654"
        ref.rotate()
        self.assertEqual(resolve_secret("T017_TEST_KEY"), "sk-rotated-value-987654")

    def test_sanitize_masks_value(self):
        text = "request failed with key sk-real-secret-value-123456 at endpoint"
        sanitized = sanitize_text(text)
        self.assertNotIn("sk-real-secret-value", sanitized)
        self.assertIn("***T017_TEST_KEY***", sanitized)


if __name__ == "__main__":
    import unittest
    unittest.main(module="apps.agent_api.tests.test_secrets", argv=["x", "-v", 2], exit=False)
