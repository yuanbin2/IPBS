"""B-106/T005: 解析器注册表（FR-003/D03）。

统一入口 parse_document(content_type, payload) → ParseResult：
- text：结构 {text, quality_state, source_locations, warnings}
- quality_state ∈ ready（可靠就绪）/ needs_review（低质量/扫描件，须人工校对，不得直接入索引标记可靠）
- 来源定位：页码（PDF）或段落序号，保证可回到原文（FR-003）
- 资源/质量限制（冻结值，FR-003「冻结各格式资源/质量限制」）：
  MAX_PAYLOAD_BYTES=20MB、MAX_PDF_PAGES=200、SCANNED_TEXT_THRESHOLD=100 字符/页
- 未支持格式明确拒绝（unsupported_content_type），绝不静默当作纯文本吞掉。
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger("rag_parsers")

MAX_PAYLOAD_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 200
SCANNED_TEXT_THRESHOLD = 100  # 每页平均可见字符低于此值视为扫描件/低质量


@dataclass
class ParseResult:
    text: str
    quality_state: str = "ready"          # ready | needs_review | failed
    source_locations: list[dict] = field(default_factory=list)  # [{"page": n}] 或 [{"paragraph": n}]
    warnings: list[str] = field(default_factory=list)


class UnsupportedContentTypeError(ValueError):
    pass


class PayloadTooLargeError(ValueError):
    pass


def _check_size(payload: bytes) -> None:
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise PayloadTooLargeError(f"payload {len(payload)} bytes exceeds {MAX_PAYLOAD_BYTES} limit")


def _parse_text(payload: bytes) -> ParseResult:
    text = payload.decode("utf-8", errors="replace")
    paragraphs = [seg for seg in re.split(r"\n\s*\n", text) if seg.strip()]
    locations = [{"paragraph": i + 1} for i in range(len(paragraphs))]
    return ParseResult(text=text, source_locations=locations)


def _parse_html(payload: bytes) -> ParseResult:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(payload.decode("utf-8", errors="replace"), "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer"]):
        tag.decompose()  # 导航/脚本/页头页脚去除（FR-003 结构清洗约定）
    text = soup.get_text(separator="\n", strip=True)
    warnings = []
    if len(text) < SCANNED_TEXT_THRESHOLD:
        warnings.append("extracted text below threshold")
    return ParseResult(text=text, warnings=warnings)


def _parse_pdf(payload: bytes) -> ParseResult:
    from io import BytesIO

    from pypdf import PdfReader

    reader = PdfReader(BytesIO(payload))
    pages = len(reader.pages)
    if pages > MAX_PDF_PAGES:
        raise PayloadTooLargeError(f"pdf pages {pages} exceeds {MAX_PDF_PAGES} limit")
    parts: list[str] = []
    locations: list[dict] = []
    for index, page in enumerate(reader.pages, start=1):
        page_text = (page.extract_text() or "").strip()
        if page_text:
            parts.append(page_text)
            locations.append({"page": index})
    text = "\n\n".join(parts)
    quality = "ready"
    warnings = []
    per_page = len(text) / max(pages, 1)
    if per_page < SCANNED_TEXT_THRESHOLD:
        # 扫描件/纯图 PDF：明确进入人工校对，绝不标记可靠就绪（FR-003 硬门槛）
        quality = "needs_review"
        warnings.append(f"scanned-or-low-quality pdf: {per_page:.0f} chars/page")
    return ParseResult(text=text, quality_state=quality, source_locations=locations, warnings=warnings)


def _parse_docx(payload: bytes) -> ParseResult:
    try:
        from io import BytesIO

        import docx  # 可选依赖（python-docx）
    except ImportError:
        return ParseResult(
            text="",
            quality_state="needs_review",
            warnings=["docx parser not enabled (python-docx not installed)"],
        )
    document = docx.Document(BytesIO(payload))
    paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
    text = "\n\n".join(paragraphs)
    locations = [{"paragraph": i + 1} for i in range(len(paragraphs))]
    return ParseResult(text=text, quality_state="ready", source_locations=locations)


# 注册表：content_type 前缀 → 解析器（显式注册，未支持格式明确拒绝）
PARSERS: dict[str, object] = {
    "text/plain": _parse_text,
    "text/markdown": _parse_text,
    "text/html": _parse_html,
    "application/pdf": _parse_pdf,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": _parse_docx,
}

SUPPORTED_CONTENT_TYPES = sorted(PARSERS.keys())


def parse_document(content_type: str, payload: bytes) -> ParseResult:
    _check_size(payload)
    if content_type in PARSERS:
        return PARSERS[content_type](payload)
    # 图片/音频/视频等：明确不支持
    raise UnsupportedContentTypeError(f"unsupported content type: {content_type}; supported={SUPPORTED_CONTENT_TYPES}")
