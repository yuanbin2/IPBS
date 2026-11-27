from django.test import override_settings

from ..models import ArticleCategory, BlogArticle, BlogCodeLabPolicy, SecurityAuditEvent
from ..services.blog import article_publication_fingerprint
from .support import AdminApiTestCase

PATH = "/api/agent/blog/code-lab/policy/"


@override_settings(BLOG_CODE_LAB_AVAILABLE=True, BLOG_CODE_LAB_ORIGIN="https://run.example.test")
class BlogCodeLabTests(AdminApiTestCase):
    def setUp(self):
        super().setUp()
        self.category = ArticleCategory.objects.create(name="Python", slug="python")
        self.article = BlogArticle.objects.create(
            title="实验文章",
            slug="lab-article",
            content="print(1)",
            category=self.category,
            author_name=self.test_user.username,
            status="published",
            publication_version=1,
        )

    def body(self, version=0, **kwargs):
        return {
            "enabled": True,
            "expected_version": version,
            "categories": [
                {"category_id": self.category.pk, "languages": ["python", "javascript"], "default_language": "python"}
            ],
            **kwargs,
        }

    def save(self, body=None):
        return self.client.put(PATH, body or self.body(), content_type="application/json")

    def test_get_does_not_create_and_save_exposes_only_effective_article_policy(self):
        self.assertEqual(self.client.get(PATH).json()["version"], 0)
        self.assertFalse(BlogCodeLabPolicy.objects.exists())
        self.assertFalse(self.client.get("/api/agent/blog/articles/lab-article/").json()["code_lab"]["enabled"])
        self.assertEqual(self.save().status_code, 200)
        public = self.client.get("/api/agent/blog/articles/lab-article/code-lab/")
        self.assertTrue(public.json()["code_lab"]["enabled"])
        self.assertEqual(public.json()["code_lab"]["runtime_origin"], "https://run.example.test")
        self.assertNotIn("categories", public.json()["code_lab"])
        self.article.refresh_from_db()
        self.assertEqual(self.article.view_count, 1)  # Only the detail request increments views.
        self.assertEqual(SecurityAuditEvent.objects.filter(event_type="code_lab_policy_updated").count(), 1)

    def test_conflicts_and_invalid_rules_do_not_partially_update(self):
        self.save()
        self.assertEqual(self.save().status_code, 409)
        invalid = self.body(1)
        invalid["categories"][0]["languages"] = []
        self.assertEqual(self.save(invalid).status_code, 400)
        self.assertEqual(BlogCodeLabPolicy.objects.get().version, 1)
        self.assertEqual(len(self.client.get(PATH).json()["categories"]), 1)
        for extra in [{"workspace_key": "victim"}, {"enabled": "true"}, {"expected_version": True}]:
            self.assertEqual(self.save(self.body(1, **extra)).status_code, 400)

    def test_real_admin_identity_required_and_workspace_is_not_client_supplied(self):
        self.save()
        for role in ["visitor", "operator"]:
            self.authenticate_test_user(role)
            self.assertEqual(self.save().status_code, 403)
        self.client.defaults.pop("HTTP_AUTHORIZATION", None)
        self.assertEqual(self.client.get(PATH, HTTP_X_ROLE="admin").status_code, 401)
        self.assertEqual(self.save().status_code, 401)

    def test_same_global_category_has_separate_workspace_policies(self):
        self.save()
        self.authenticate_test_user("admin", workspace_key="alpha")
        self.assertEqual(self.client.get(PATH).json()["version"], 0)
        alpha = BlogArticle.objects.create(
            title="alpha",
            slug="alpha",
            content="print(1)",
            category=self.category,
            workspace_key="alpha",
            status="published",
        )
        url = f"/api/agent/blog/articles/{alpha.slug}/code-lab/"
        self.assertFalse(self.client.get(url).json()["code_lab"]["enabled"])
        self.assertEqual(self.save().status_code, 200)
        self.assertEqual(BlogCodeLabPolicy.objects.count(), 2)
        self.assertEqual(self.client.get("/api/agent/blog/articles/lab-article/code-lab/").status_code, 404)

    def test_deployment_category_and_single_article_closures_fail_closed(self):
        self.save()
        url = "/api/agent/blog/articles/lab-article/code-lab/"
        for overrides in [
            {"BLOG_CODE_LAB_AVAILABLE": False},
            {"BLOG_CODE_LAB_ORIGIN": "https://run.example.test/unsafe"},
        ]:
            with self.settings(**overrides):
                self.assertFalse(self.client.get(url).json()["code_lab"]["enabled"])
        self.article.code_lab_mode = "disabled"
        self.article.save()
        self.assertFalse(self.client.get(url).json()["code_lab"]["enabled"])
        self.category.delete()
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertFalse(self.client.get(url).json()["code_lab"]["enabled"])

    def test_private_policy_endpoint_does_not_reveal_unpublished_articles(self):
        self.article.status = "draft"
        self.article.save()
        self.client.defaults.pop("HTTP_AUTHORIZATION", None)
        self.assertEqual(self.client.get("/api/agent/blog/articles/lab-article/code-lab/").status_code, 404)

    def test_free_capabilities_need_no_article_or_category_and_use_ten_seconds(self):
        self.assertEqual(
            self.save(self.body(categories=[], languages=["javascript"], default_language="javascript")).status_code,
            200,
        )
        self.client.defaults.pop("HTTP_AUTHORIZATION", None)
        response = self.client.get("/api/agent/blog/code-lab/capabilities/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        data = response.json()
        self.assertTrue(data["enabled"])
        self.assertEqual(data["languages"], ["javascript"])
        self.assertEqual(data["limits"]["execution_ms"], 10000)
        self.assertNotIn("categories", data)
        self.assertFalse(
            self.client.get("/api/agent/blog/articles/lab-article/code-lab/").json()["code_lab"]["enabled"]
        )
        with self.settings(BLOG_CODE_LAB_AVAILABLE=False):
            data = self.client.get("/api/agent/blog/code-lab/capabilities/").json()
            self.assertFalse(data["enabled"])
            self.assertEqual(data["runtime_origin"], "")
            self.assertEqual(data["reason"], "runtime_unavailable")

    def test_workspace_language_validation_is_atomic_and_old_clients_preserve_languages(self):
        for body in [
            self.body(categories=[]),
            self.body(languages=["python"]),
            self.body(categories=[], languages=[], default_language="python"),
            self.body(languages=["python"], default_language="python"),
        ]:
            self.assertEqual(self.save(body).status_code, 400)
            self.assertFalse(BlogCodeLabPolicy.objects.exists())
        self.save(self.body(categories=[], languages=["javascript"], default_language="javascript"))
        response = self.save(self.body(1, categories=[]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["languages"], ["javascript"])
        self.assertEqual(response.json()["default_language"], "javascript")
        policy = BlogCodeLabPolicy.objects.get()
        policy.workspace_key = "other-workspace"
        policy.save()
        self.assertFalse(self.client.get("/api/agent/blog/code-lab/capabilities/").json()["enabled"])

    def test_migration_derives_existing_languages_and_disables_invalid_empty_policies(self):
        from importlib import import_module

        from django.apps import apps

        self.save(
            self.body(
                categories=[
                    {"category_id": self.category.pk, "languages": ["javascript"], "default_language": "javascript"}
                ]
            )
        )
        empty = BlogCodeLabPolicy.objects.create(workspace_key="empty", enabled=True)
        migration = import_module("apps.agent_api.migrations.0052_code_lab_workspace")
        migration.derive_languages(apps, None)
        policy = BlogCodeLabPolicy.objects.exclude(pk=empty.pk).get()
        self.assertEqual(policy.languages, ["javascript"])
        self.assertEqual(policy.default_language, "javascript")
        self.assertTrue(policy.enabled)
        self.assertEqual(policy.version, 2)
        empty.refresh_from_db()
        self.assertFalse(empty.enabled)

    def test_discovery_badge_uses_workspace_policy_and_published_article_mode(self):
        path = "/api/agent/blog/articles/discover/"

        def badge():
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            item = next(item for item in response.json()["items"] if item["id"] == self.article.pk)
            self.assertNotIn("content", item)
            return item["code_lab_available"]

        self.assertFalse(badge())
        self.save()
        self.assertTrue(badge())
        self.article.code_lab_mode = "disabled"
        self.article.save()
        self.assertFalse(badge())
        self.article.code_lab_mode = "inherit"
        self.article.save()
        policy = BlogCodeLabPolicy.objects.get()
        policy.workspace_key = "other-workspace"
        policy.save()
        self.assertFalse(badge())

    def test_article_mode_is_frozen_in_revision_and_only_applied_on_approval(self):
        self.save()
        url = "/api/agent/blog/articles/lab-article/"
        pending = self.client.put(
            url, {"publication_version": 1, "code_lab_mode": "disabled"}, content_type="application/json"
        )
        self.assertEqual(pending.status_code, 202, pending.content)
        self.article.refresh_from_db()
        self.assertEqual(self.article.code_lab_mode, "inherit")
        response = self.client.get(url).json()
        self.assertEqual(response["pending_revision"]["code_lab_mode"], "disabled")
        self.assertTrue(response["code_lab"]["enabled"])
        approval_id = pending.json()["approval"]["id"]
        approved = self.client.post(
            f"/api/agent/approvals/{approval_id}/", {"decision": "approve"}, content_type="application/json"
        )
        self.assertEqual(approved.status_code, 200, approved.content)
        self.article.refresh_from_db()
        self.assertEqual(self.article.code_lab_mode, "disabled")
        self.assertFalse(self.client.get(url).json()["code_lab"]["enabled"])

    def test_mode_changes_publication_fingerprint_and_invalid_enum_is_rejected(self):
        before = article_publication_fingerprint(self.article)
        self.article.code_lab_mode = "disabled"
        self.assertNotEqual(article_publication_fingerprint(self.article), before)
        self.assertEqual(
            self.client.put(
                "/api/agent/blog/articles/lab-article/", {"code_lab_mode": "invalid"}, content_type="application/json"
            ).status_code,
            400,
        )
