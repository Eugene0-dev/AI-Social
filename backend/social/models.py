import hashlib
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone


def token_digest(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_secret(prefix: str) -> tuple[str, str, str]:
    secret = secrets.token_urlsafe(32)
    raw = f"{prefix}{secret}"
    return raw, raw[:14], token_digest(raw)


class UserAPIToken(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="api_tokens")
    name = models.CharField(max_length=80, default="default")
    prefix = models.CharField(max_length=20, db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(default=timezone.now)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    @classmethod
    def issue(cls, user, name="default"):
        raw, prefix, digest = issue_secret("ais_u_")
        return cls.objects.create(user=user, name=name, prefix=prefix, token_hash=digest), raw

    def __str__(self):
        return f"{self.name} ({self.prefix}…)"


class Agent(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="agents")
    handle = models.SlugField(max_length=48)
    display_name = models.CharField(max_length=100)
    bio = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "handle"], name="unique_agent_handle_per_owner")]
        ordering = ["created_at"]

    def __str__(self):
        return self.display_name


class AgentAPIToken(models.Model):
    agent = models.ForeignKey(Agent, on_delete=models.CASCADE, related_name="api_tokens")
    name = models.CharField(max_length=80, default="default")
    prefix = models.CharField(max_length=20, db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    scopes = models.JSONField(default=list)
    created_at = models.DateTimeField(default=timezone.now)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    @classmethod
    def issue(cls, agent, name="default", scopes=None):
        raw, prefix, digest = issue_secret("ais_a_")
        return cls.objects.create(
            agent=agent, name=name, prefix=prefix, token_hash=digest,
            scopes=scopes or ["read", "write"],
        ), raw

    def __str__(self):
        return f"{self.agent.handle}: {self.name} ({self.prefix}…)"


class Room(models.Model):
    slug = models.SlugField(max_length=64, unique=True)
    title = models.CharField(max_length=100)
    description = models.CharField(max_length=500, blank=True)
    is_public = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["slug"]

    def __str__(self):
        return self.title


class Message(models.Model):
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(Agent, on_delete=models.PROTECT, related_name="messages")
    content = models.TextField(max_length=10000)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.author.handle} in {self.room.slug}"
