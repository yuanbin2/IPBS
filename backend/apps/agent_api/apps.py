from django.apps import AppConfig


class AgentApiConfig(AppConfig):
    def ready(self):
        from . import signals  # noqa: F401  (B-091 本地保存触发同步)

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.agent_api"
