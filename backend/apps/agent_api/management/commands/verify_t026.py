"""B-121/T026: 格式样本与原文对照验证（FR-003/A003）。

七场景（合成样本确定性验证）：
  S1 文本/Markdown 对照：解析文本与原文一致 + 段落定位正确
  S2 HTML 结构清洗对照：正文保留、script/nav 剔除
  S3 真实 PDF 对照：单页文本 PDF 解析 → 原文对照 + 页码定位
  S4 扫描件检测：无文本层 PDF → needs_review（绝不标记可靠就绪）
  S5 损坏输入可解释拒绝：损坏 PDF 字节流 → 明确错误不 crash
  S6 超限反馈：>20MB → PayloadTooLargeError 明确拒绝
  S7 未支持格式拒绝：image/png → unsupported_content_type
"""

import json
from io import BytesIO

from django.core.management.base import BaseCommand

from apps.agent_api.services.rag.parsers import (
    PayloadTooLargeError,
    UnsupportedContentTypeError,
    parse_document,
)


def make_pdf(pages_text: list[str]) -> bytes:
    """用 pypdf 生成最小 PDF（每页一段文本）——确定性合成样本。"""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import RectangleObject

    writer = PdfWriter()
    for text in pages_text:
        page = writer.add_blank_page(width=595, height=842)
        # pypdf 写文本需要 content stream——手工构造最小内容流
        escaped = text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        content = f"BT 50 800 Td ({escaped}) Tj ET".encode("latin-1", errors="replace")
        from pypdf.generic import DecodedStreamObject, NameObject

        stream = DecodedStreamObject()
        stream.set_data(content)
        page[NameObject("/Contents")] = writer._add_object(stream)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


class Command(BaseCommand):
    help = "T026 format sample & source-comparison verification"

    def handle(self, *args, **options):
        results = {}
        results["S1_text_roundtrip"] = self._s1_text()
        results["S2_html_cleaning"] = self._s2_html()
        results["S3_pdf_roundtrip"] = self._s3_pdf()
        results["S4_scanned_detection"] = self._s4_scanned()
        results["S5_corrupt_input"] = self._s5_corrupt()
        results["S6_oversize_feedback"] = self._s6_oversize()
        results["S7_unsupported_type"] = self._s7_unsupported()
        self.stdout.write(json.dumps(results, ensure_ascii=False, indent=1))
        failed = [k for k, v in results.items() if not v["pass"]]
        self.stdout.write("T026-RESULT: " + ("ALL-PASS" if not failed else f"FAILED {failed}"))

    def _s1_text(self) -> dict:
        original = "第一段内容。\n\n第二段内容。\n\n第三段内容。"
        result = parse_document("text/markdown", original.encode("utf-8"))
        ok = result.quality_state == "ready" and result.text.strip() == original.strip() and len(result.source_locations) == 3
        return {"pass": ok, "paragraphs": len(result.source_locations), "quality": result.quality_state}

    def _s2_html(self) -> dict:
        html = "<html><body><nav>导航</nav><script>evil()</script><p>正文第一句。</p><p>正文第二句。</p></body></html>".encode("utf-8")
        result = parse_document("text/html", html)
        keep = "正文第一句" in result.text
        drop = "evil()" not in result.text and "导航" not in result.text
        return {"pass": keep and drop, "kept_body": keep, "dropped_noise": drop}

    def _s3_pdf(self) -> dict:
        # 合成样本用英文（无字体映射的合成 PDF 提不出中文；真实中文 PDF 走生产入库链路）
        payload = make_pdf(["Retrieval-Augmented Generation is RAG."])
        result = parse_document("application/pdf", payload)
        ok = "Retrieval" in result.text and any(loc.get("page") == 1 for loc in result.source_locations)
        return {"pass": ok, "pages": len(result.source_locations), "quality": result.quality_state}

    def _s4_scanned(self) -> dict:
        # 无文本层的 PDF（纯空白页）→ 解析文本近零 → needs_review
        payload = make_pdf([""])  # 空文本页（模拟扫描件无文本层）
        result = parse_document("application/pdf", payload)
        ok = result.quality_state == "needs_review"
        return {"pass": ok, "quality": result.quality_state, "warnings": result.warnings[:1]}

    def _s5_corrupt(self) -> dict:
        corrupt = b"%PDF-1.4 this is not a real pdf body \x00\xff\xfe garbage"
        try:
            parse_document("application/pdf", corrupt)
            return {"pass": False, "note": "corrupt input did not raise"}
        except Exception as exc:
            explainable = (
                type(exc).__name__.startswith(("Pdf", "Empty", "Value", "Parse"))  # pypdf 错误族均可解释
                or "stream" in str(exc).lower() or "pdf" in str(exc).lower() or "trailer" in str(exc).lower()
            )
            return {"pass": explainable, "error": f"{type(exc).__name__}: {str(exc)[:60]}"}

    def _s6_oversize(self) -> dict:
        try:
            parse_document("text/plain", b"x" * (21 * 1024 * 1024))
            return {"pass": False, "note": "oversize payload was not rejected"}
        except PayloadTooLargeError as exc:
            return {"pass": True, "error": str(exc)[:60]}

    def _s7_unsupported(self) -> dict:
        try:
            parse_document("image/png", b"\x89PNG")
            return {"pass": False, "note": "unsupported type was not rejected"}
        except UnsupportedContentTypeError as exc:
            return {"pass": True, "error": str(exc)[:80]}
