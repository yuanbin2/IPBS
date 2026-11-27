from django.conf import settings
from django.db import models

from .constants import DEFAULT_WORKSPACE_KEY


class UserProfile(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        OPERATOR = "operator", "Operator"
        VISITOR = "visitor", "Visitor"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, related_name="agent_profile", on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.VISITOR)
    workspace_key = models.CharField(max_length=80, default=DEFAULT_WORKSPACE_KEY, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user_id"]


class SecurityAuditEvent(models.Model):
    class EventType(models.TextChoices):
        LOGIN = "login", "Login"
        ACCESS_DENIED = "access_denied", "Access denied"
        SENSITIVE_INPUT = "sensitive_input", "Sensitive input"
        OUTPUT_REDACTED = "output_redacted", "Output redacted"
        TOOL_BLOCKED = "tool_blocked", "Tool blocked"
        CODE_LAB_POLICY_UPDATED = "code_lab_policy_updated", "Code lab policy updated"
        COMMENT_MODERATED = "comment_moderated", "Comment moderated"
        COMMENT_REPORT_REVIEWED = "comment_report_reviewed", "Comment report reviewed"
        BLOG_INTERACTION_RESTRICTED = "blog_interaction_restricted", "Blog interaction restricted"
        BLOG_INTERACTION_LIFTED = "blog_interaction_lifted", "Blog interaction lifted"
        BLOG_INTERACTION_APPEALED = "blog_interaction_appealed", "Blog interaction appealed"
        BLOG_INTERACTION_APPEAL_REVIEWED = "blog_interaction_appeal_reviewed", "Blog interaction appeal reviewed"

    event_type = models.CharField(max_length=40, choices=EventType.choices)
    actor = models.CharField(max_length=120, blank=True)
    role = models.CharField(max_length=20, blank=True)
    workspace_key = models.CharField(max_length=80, default=DEFAULT_WORKSPACE_KEY, db_index=True)
    path = models.CharField(max_length=240, blank=True)
    detail = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
