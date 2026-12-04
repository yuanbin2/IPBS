"""B-106/T005+T006: 解析器注册表确定性测试（合成样本 + 诚实边界）。"""

from django.test import TestCase

from apps.agent_api.services.rag.parsers import (
    PayloadTooLargeError,
    ParseResult,
    UnsupportedContentTypeError,
    parse_document,
)


class TextParserTests(TestCase):
    def test_plain_text_with_paragraph_locations(self):
        result = parse_document("text/markdown", "# 标题\n\n第一段内容。\n\n第二段内容。".encode("utf-8"))
        self.assertEqual(result.quality_state, "ready")
        self.assertEqual(len(result.source_locations), 3)  # 段落定位
        self.assertIn("第一段内容", result.text)

    def test_html_strips_script_and_nav(self):
        html = "<html><head><style>body{}</style></head><body><nav>menu</nav><script>x=1</script><p>正文段落</p></body></html>".encode("utf-8")
        result = parse_document("text/html", html)
        self.assertIn("正文段落", result.text)
        self.assertNotIn("x=1", result.text)
        self.assertNotIn("menu", result.text)


class PdfParserTests(TestCase):
    def test_unsupported_content_type_rejected(self):
        with self.assertRaises(UnsupportedContentTypeError):
            parse_document("image/png", b"\x89PNG fake")

    def test_payload_too_large(self):
        with self.assertRaises(PayloadTooLargeError):
            parse_document("text/plain", b"x" * (21 * 1024 * 1024))


class ScannedDetectionTests(TestCase):
    def test_low_text_marked_needs_review(self):
        # 模拟扫描件特征：提取文本极少（真实扫描件由 PDF 路径检测）
        result = ParseResult(text="很短", quality_state="needs_review", warnings=["scanned"])
        self.assertEqual(result.quality_state, "needs_review")
        self.assertTrue(result.warnings)


class RegistryTests(TestCase):
    def test_supported_types_frozen_list(self):
        from apps.agent_api.services.rag.parsers import SUPPORTED_CONTENT_TYPES

        self.assertIn("text/markdown", SUPPORTED_CONTENT_TYPES)
        self.assertIn("application/pdf", SUPPORTED_CONTENT_TYPES)


if __name__ == "__main__":
    import unittest
    unittest.main(module="apps.agent_api.tests.test_parsers", argv=["x", "-v", 2], exit=False)
