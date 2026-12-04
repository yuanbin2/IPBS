"""B-104/T007: 来源版本/去重/墓碑 确定性测试。"""

from django.test import TestCase

from apps.agent_api.models import KnowledgeBase, Document
from apps.agent_api.services.rag.ingest import document_fingerprint, upsert_document_version, tombstone_document


class SourceVersionTests(TestCase):
    def setUp(self):
        self.kb = KnowledgeBase.objects.create(name="t007-kb", workspace_key="t007")

    def test_fingerprint_stable(self):
        self.assertEqual(document_fingerprint("abc"), document_fingerprint("abc"))
        self.assertNotEqual(document_fingerprint("abc"), document_fingerprint("abd"))

    def test_create_then_unchanged(self):
        doc, action = upsert_document_version(self.kb, "t1", "内容一")
        self.assertEqual(action, "created")
        v1 = doc.source_version
        doc2, action2 = upsert_document_version(self.kb, "t1", "内容一", document=doc)
        self.assertEqual(action2, "unchanged")
        self.assertEqual(doc2.source_version, v1)  # 同指纹不升版本

    def test_update_bumps_version_and_generation(self):
        doc, _ = upsert_document_version(self.kb, "t2", "旧内容")
        gen_before = doc.desired_ingestion_generation
        doc2, action = upsert_document_version(self.kb, "t2", "新内容", document=doc)
        self.assertEqual(action, "updated")
        self.assertEqual(doc2.source_version, 2)
        self.assertEqual(doc2.desired_ingestion_generation, gen_before + 1)

    def test_dedup_merges_duplicate(self):
        doc_a, _ = upsert_document_version(self.kb, "dup", "相同内容")
        doc_b = Document.objects.create(knowledge_base=self.kb, title="dup-copy", content_text="旧草稿")
        merged, action = upsert_document_version(self.kb, "dup", "相同内容", document=doc_b)
        self.assertEqual(action, "dedup-merged")
        self.assertEqual(merged.pk, doc_a.pk)
        doc_b.refresh_from_db()
        self.assertTrue(doc_b.tombstone)  # 重复文档墓碑化

    def test_tombstone_excluded_from_search_queryset(self):
        doc, _ = upsert_document_version(self.kb, "gone", "将被撤权的内容")
        visible = Document.objects.filter(knowledge_base=self.kb, tombstone=False).count()
        self.assertEqual(visible, 1)
        tombstone_document(doc, "permission-revoked")
        visible = Document.objects.filter(knowledge_base=self.kb, tombstone=False).count()
        self.assertEqual(visible, 0)
        doc.refresh_from_db()
        self.assertEqual(doc.tombstone_reason, "permission-revoked")


if __name__ == "__main__":
    import django, os
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    import unittest
    unittest.main(module="apps.agent_api.tests.test_source_version", argv=["x", "-v", 2], exit=False)
