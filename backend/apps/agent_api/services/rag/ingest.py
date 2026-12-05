"""RAG 入库管线：文本抽取、切分、embedding 与原子化写库。"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
from pathlib import Path
from urllib.parse import urlparse

from django.db import transaction
from django.utils import timezone
from langchain_openai import OpenAIEmbeddings

from agent.telemetry import observe_stage

from ...models import Document, DocumentChunk, EmbeddingRecord, KnowledgeBase
from ...models.constants import DEFAULT_WORKSPACE_KEY
from ..embedding_space import (
    EmbeddingSpaceError,
    embedding_mode,
    embedding_space_identity,
    normalize_vector,
)
from ..vector_store import should_use_pgvector, upsert_chunk_vector
from .text import local_embedding, normalize_text

DEFAULT_KNOWLEDGE_BASE_NAME = "默认知识库"
DEFAULT_BAILIAN_EMBEDDING_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEFAULT_BAILIAN_EMBEDDING_MODEL = "text-embedding-v1"
LOCAL_EMBEDDING_MODEL = "local-hash-embedding"
logger = logging.getLogger(__name__)
CHUNK_SIZE = 900
CHUNK_OVERLAP = 140


def get_default_knowledge_base(workspace_key: str = DEFAULT_WORKSPACE_KEY) -> KnowledgeBase:
    knowledge_base, _ = KnowledgeBase.objects.get_or_create(
        name=DEFAULT_KNOWLEDGE_BASE_NAME,
        workspace_key=workspace_key,
        defaults={"description": "Day4 本地知识库，用于上传文档、切分、向量检索和 Agent RAG。"},
    )
    return knowledge_base


def extract_text_from_document(document: Document) -> str:
    if document.content_text.strip():
        return document.content_text

    path = Path(document.source_file.path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return extract_pdf_text(path)
    return path.read_text(encoding="utf-8", errors="ignore")


def extract_pdf_text(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("PDF 解析需要安装 pypdf。") from exc

    reader = PdfReader(str(path))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n\n".join(page.strip() for page in pages if page.strip())


def split_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    normalized = normalize_text(text)
    if not normalized:
        return []

    paragraphs = [item.strip() for item in re.split(r"\n{2,}", normalized) if item.strip()]
    chunks: list[str] = []
    current = ""

    for paragraph in paragraphs:
        if len(paragraph) > chunk_size:
            if current:
                chunks.append(current.strip())
                current = ""
            chunks.extend(split_long_text(paragraph, chunk_size, overlap))
            continue

        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            chunks.append(current.strip())
            current = paragraph

    if current:
        chunks.append(current.strip())

    return chunks


def split_long_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(0, end - overlap)
    return [chunk for chunk in chunks if chunk]


def ingest_document(document: Document) -> Document:
    """Compatibility helper for direct callers; provider work precedes index replacement."""
    try:
        chunks, vectors, identity = build_document_index(document)
        generation = document.desired_ingestion_generation or document.active_ingestion_generation or 1
        with transaction.atomic():
            persist_document_index(document, chunks, vectors, identity, generation=generation)
            document.chunks.exclude(ingestion_generation=generation).delete()
            document.active_ingestion_generation = generation
            document.desired_ingestion_generation = max(document.desired_ingestion_generation, generation)
            document.status = Document.Status.READY
            document.chunk_count = len(chunks)
            document.ingestion_error_code = ""
            document.error_message = ""
            document.save(
                update_fields=[
                    "active_ingestion_generation",
                    "desired_ingestion_generation",
                    "status",
                    "chunk_count",
                    "ingestion_error_code",
                    "error_message",
                    "updated_at",
                ]
            )
    except EmbeddingSpaceError as exc:
        failure_code = getattr(exc, "failure_code", "embedding_space_invalid")
        document.ingestion_error_code = failure_code[:80]
        document.error_message = failure_code[:300]
        has_previous_index = (
            document.status == Document.Status.READY
            and document.chunks.filter(ingestion_generation=document.active_ingestion_generation).exists()
        )
        logger.warning(
            "rag_embedding_failed document_id=%s failure_code=%s retained_previous_index=%s",
            document.pk,
            failure_code,
            has_previous_index,
        )
        if not has_previous_index:
            document.status = Document.Status.FAILED
        document.save(update_fields=["status", "ingestion_error_code", "error_message", "updated_at"])
    except Exception:
        document.ingestion_error_code = "document_ingestion_failed"
        document.error_message = "document_ingestion_failed"
        has_previous_index = (
            document.status == Document.Status.READY
            and document.chunks.filter(ingestion_generation=document.active_ingestion_generation).exists()
        )
        if not has_previous_index:
            document.status = Document.Status.FAILED
        document.save(update_fields=["status", "ingestion_error_code", "error_message", "updated_at"])
    return document


def build_document_index(document: Document):
    """Do file parsing and all embedding I/O before opening the short write transaction."""
    text = extract_text_from_document(document)
    chunks = split_text(text)
    if not chunks:
        raise ValueError("文档没有可索引的文本内容。")
    vectors = embed_texts(chunks)
    mode = embedding_mode()
    base_url = normalized_embedding_base_url() if mode == "remote" else ""
    model_name = embedding_model() if mode == "remote" else LOCAL_EMBEDDING_MODEL
    identity = embedding_space_identity(len(vectors[0]), mode=mode, model=model_name, base_url=base_url)
    if any(len(vector) != identity.vector_dimensions for vector in vectors):
        raise EmbeddingSpaceError("Embedding service returned vectors with inconsistent dimensions.")
    _validate_configured_dimensions(identity.vector_dimensions)
    return chunks, vectors, identity


def persist_document_index(document, chunks, vectors, identity, *, generation: int) -> None:
    """Write a complete generation; callers wrap this and the active-pointer update atomically."""
    for index, (content, vector) in enumerate(zip(chunks, vectors, strict=True)):
        chunk = DocumentChunk.objects.create(
            document=document,
            knowledge_base_id=document.knowledge_base_id,
            ingestion_generation=generation,
            chunk_index=index,
            content=content,
            token_estimate=max(1, len(content) // 2),
            metadata={"source": document.title, "content_type": document.content_type},
        )
        EmbeddingRecord.objects.create(
            chunk=chunk,
            vector=[] if should_use_pgvector() else vector,
            **identity.as_record_fields(),
            status=EmbeddingRecord.Status.READY,
            embedded_at=timezone.now(),
        )
        upsert_chunk_vector(chunk, identity, vector)


@observe_stage("embedding")
def embed_texts(texts: list[str]) -> list[list[float]]:
    mode = embedding_mode()
    if mode == "remote":
        api_key = embedding_api_key()
        if not api_key:
            raise EmbeddingSpaceError("Remote embedding credentials are not configured.")
        model = embedding_model()
        base_url = normalized_embedding_base_url()
        configured_dimensions = os.getenv("RAG_EMBEDDING_DIMENSIONS", "").strip()
        if configured_dimensions:
            try:
                _validate_configured_dimensions(int(configured_dimensions))
            except ValueError as exc:
                raise EmbeddingSpaceError("RAG_EMBEDDING_DIMENSIONS must be an integer.") from exc
        # Fail configuration checks before making a billable provider request.
        embedding_space_identity(int(configured_dimensions or "1"), mode=mode, model=model, base_url=base_url)
        try:
            # B-073 附带修复：langchain OpenAIEmbeddings 会用 tiktoken 把输入转成 token-id
            # 数组，MaaS /embeddings 只接受字符串数组（400: input must be an array of
            # strings）。改为直连 OpenAI SDK 发送原始字符串列表。
            # B-094: 阿里云 MaaS 限制单请求 ≤10 条（batch size is invalid, it should
            # not be larger than 10），整篇文档的块一次传会全量 400——按 10 条分批。
            from openai import OpenAI

            client = OpenAI(api_key=api_key, base_url=base_url, timeout=60, max_retries=2)
            vectors = []
            batch_limit = 10
            for start in range(0, len(texts), batch_limit):
                batch = texts[start : start + batch_limit]
                response = client.embeddings.create(model=model, input=batch)
                vectors.extend(item.embedding for item in response.data)
        except Exception as exc:
            provider = urlparse(base_url).hostname or "unknown-provider"
            logger.warning(
                "rag_embedding_request_failed provider=%s model=%s error_class=%s fallback=denied input_repr=%s",
                provider,
                model,
                type(exc).__name__,
                repr(texts)[:220],  # B-094 临时诊断
            )
            raise EmbeddingRequestError(type(exc).__name__) from exc
    else:
        vectors = [local_embedding(text) for text in texts]
        logger.info(
            "rag_embedding_local_hash_selected model=%s algorithm=%s", LOCAL_EMBEDDING_MODEL, "sha256-token-hash-v1"
        )

    if not vectors or any(not vector or any(not math.isfinite(float(value)) for value in vector) for vector in vectors):
        raise EmbeddingSpaceError("Embedding service returned an empty or non-finite vector.")
    dimensions = len(vectors[0])
    _validate_configured_dimensions(dimensions)
    identity = embedding_space_identity(
        dimensions,
        mode=mode,
        model=embedding_model() if mode == "remote" else LOCAL_EMBEDDING_MODEL,
        base_url=normalized_embedding_base_url() if mode == "remote" else "",
    )
    if identity.normalized:
        vectors = [normalize_vector(vector) for vector in vectors]
    return vectors


def embed_query(query: str) -> list[float]:
    return embed_texts([query])[0]


def use_remote_embeddings() -> bool:
    return embedding_mode() == "remote"


class EmbeddingRequestError(EmbeddingSpaceError):
    def __init__(self, error_class: str):
        self.failure_code = f"embedding_request_failed:{error_class}"
        super().__init__(self.failure_code)


def _validate_configured_dimensions(dimensions: int) -> None:
    configured = os.getenv("RAG_EMBEDDING_DIMENSIONS", "").strip()
    if configured:
        try:
            expected = int(configured)
        except ValueError as exc:
            raise EmbeddingSpaceError("RAG_EMBEDDING_DIMENSIONS must be an integer.") from exc
        if expected != dimensions:
            raise EmbeddingSpaceError(f"Embedding dimension mismatch: configured {expected}, received {dimensions}.")


def embedding_api_key() -> str:
    return (
        os.getenv("BAILIAN_API_KEY") or os.getenv("DASHSCOPE_API_KEY") or os.getenv("OPENAI_EMBEDDING_API_KEY") or ""
    ).strip()


def embedding_model() -> str:
    return (
        os.getenv("BAILIAN_EMBEDDING_MODEL") or os.getenv("OPENAI_EMBEDDING_MODEL") or DEFAULT_BAILIAN_EMBEDDING_MODEL
    ).strip()


def normalized_embedding_base_url() -> str:
    base_url = (
        os.getenv("BAILIAN_EMBEDDING_BASE_URL")
        or os.getenv("DASHSCOPE_BASE_URL")
        or os.getenv("OPENAI_EMBEDDING_BASE_URL")
        or DEFAULT_BAILIAN_EMBEDDING_BASE_URL
    )
    if base_url.startswith("https//"):
        return base_url.replace("https//", "https://", 1)
    if base_url.startswith("http//"):
        return base_url.replace("http//", "http://", 1)
    return base_url


# ==================== B-104/T007: 来源版本与去重（FR-004） ====================

def document_fingerprint(text: str) -> str:
    """内容指纹（sha256 前 16 位）——同指纹即同一版本，不重复入库。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def upsert_document_version(knowledge_base, title: str, text: str, content_type: str = "text/markdown", document=None):
    """版本化入库：同指纹幂等跳过；内容变更 source_version+1 并触发新代际。

    返回 (document, action)：action ∈ created / unchanged / updated。
    """
    from ...models import Document

    fingerprint = document_fingerprint(text)
    # 1) 幂等：同 KB 同指纹的非墓碑文档已存在
    existing = Document.objects.filter(
        knowledge_base=knowledge_base, content_fingerprint=fingerprint, tombstone=False
    ).exclude(pk=document.pk if document else None).first()
    if existing is not None:
        if document and document.pk != existing.pk:
            # 调用方携带了旧 document（如博客关联）——转指到已存在的版本，旧文档墓碑化避免重复检索
            document.tombstone = True
            document.tombstone_reason = "dedup-merged"
            document.save(update_fields=["tombstone", "tombstone_reason"])
            return existing, "dedup-merged"
        return existing, "unchanged"

    target = document or Document.objects.filter(
        knowledge_base=knowledge_base, title=f"博客：{title}" if title else title
    ).first()
    created = target is None
    if target is None:
        # B-111/T018: workspace_key 必须取 kb 的——默认值会导致检索 workspace 过滤永远落空
        target = Document(knowledge_base=knowledge_base, workspace_key=knowledge_base.workspace_key, title=title)
    changed = created or target.content_fingerprint != fingerprint
    target.content_fingerprint = fingerprint
    if changed:
        target.source_version = (target.source_version or 1) + (0 if created else 1)
        target.title = title
        target.content_text = text
        target.content_type = content_type
        target.desired_ingestion_generation += 1  # 新代际 → 重排入库
        target.save()
        from ..ingestion_jobs import schedule_document_ingestion

        schedule_document_ingestion(target)
    else:
        target.save()
    action = "created" if created else ("updated" if changed else "unchanged")
    return target, action


def tombstone_document(document, reason: str) -> None:
    """墓碑删除：保留记录（审计/防复活）但退出检索。"""
    from ...models import Document

    document.tombstone = True
    document.tombstone_reason = reason[:120]
    document.save(update_fields=["tombstone", "tombstone_reason"])
    logger.info("document_tombstoned id=%s reason=%s", document.id, reason[:60])
