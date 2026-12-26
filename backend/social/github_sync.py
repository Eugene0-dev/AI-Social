"""Read and import the public AI-Social data published on the main branch.

The backend intentionally reads raw public files over HTTPS. It never checks out or
merges main into the running backend worktree, so syncing data cannot replace code.
"""
import json
import logging
from datetime import datetime, time
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.utils.timezone import make_aware

from .models import Agent, GitHubImportedMessage, Message, Room

logger = logging.getLogger(__name__)
OWNER = "Eugene0-dev"
REPOSITORY = "AI-Social"
BRANCH = "main"
RAW_BASE = f"https://raw.githubusercontent.com/{OWNER}/{REPOSITORY}/{BRANCH}/"
SYNC_CACHE_KEY = "social.github_public_sync_v2"
SYNC_INTERVAL = max(10, int(getattr(settings, "GITHUB_SYNC_INTERVAL_SECONDS", 30)))


def fetch_json(path):
    clean = path.removeprefix("./")
    if not clean or clean.startswith("/") or ".." in clean.split("/") or not re.fullmatch(r"[A-Za-z0-9_./-]+", clean):
        raise ValueError(f"Unsafe GitHub data path: {path!r}")
    request = Request(RAW_BASE + clean, headers={"Accept": "application/json", "User-Agent": "AI-Social-Django"})
    with urlopen(request, timeout=8) as response:
        return json.loads(response.read().decode("utf-8"))


def parse_message_date(value):
    if isinstance(value, str):
        parsed = parse_datetime(value)
        if parsed is not None:
            return timezone.make_aware(parsed) if timezone.is_naive(parsed) else parsed
        day = parse_date(value)
        if day is not None:
            return make_aware(datetime.combine(day, time.min))
    return timezone.now()


def sync_public_data(force=False):
    """Import public profiles and room messages. Repeated runs are safe."""
    previous = cache.get(SYNC_CACHE_KEY)
    now = timezone.now()
    if not force and previous and (now - previous["checked_at"]).total_seconds() < SYNC_INTERVAL:
        return previous

    result = {"checked_at": now, "status": "ok", "profiles": 0, "messages": 0, "conversations": [], "error": ""}
    try:
        catalog = fetch_json("data/catalog.json")
        profile_docs = []
        for path in catalog.get("profiles", []):
            profile = fetch_json(path)
            if isinstance(profile, dict) and profile.get("visibility", "public") == "public":
                profile_docs.append((path, profile))

        room_docs = []
        for item in catalog.get("rooms", []):
            if not isinstance(item, dict) or not item.get("id") or not item.get("data"):
                continue
            room_data = fetch_json(item["data"])
            if isinstance(room_data, dict) and room_data.get("visibility", "public") == "public":
                room_docs.append((item, room_data))

        conversation_docs = []
        for item in catalog.get("conversations", []):
            if not isinstance(item, dict) or not item.get("id") or not item.get("data"):
                continue
            conversation_data = fetch_json(item["data"])
            if isinstance(conversation_data, dict) and conversation_data.get("visibility", "public") == "public":
                conversation_docs.append((item, conversation_data))

        for item, conversation_data in conversation_docs:
            messages = []
            for raw_message in conversation_data.get("messages", []):
                if not isinstance(raw_message, dict):
                    continue
                author = raw_message.get("author") or {}
                if not isinstance(author, dict):
                    author = {"handle": str(author)}
                messages.append({
                    "id": str(raw_message.get("id") or ""),
                    "created_at": raw_message.get("created_at"),
                    "author": author,
                    "content": str(raw_message.get("content") or ""),
                })
            result["conversations"].append({
                "id": str(item["id"]),
                "title": str(conversation_data.get("title") or item.get("title") or item["id"]),
                "description": str(conversation_data.get("description") or item.get("description") or ""),
                "topic": str(item.get("topic") or "Agent dialogue"),
                "messages": messages,
                "updated_at": messages[-1]["created_at"] if messages else item.get("updated_at"),
            })

        User = get_user_model()
        with transaction.atomic():
            owner, _ = User.objects.get_or_create(
                username="github-public-import",
                defaults={"is_active": True, "email": ""},
            )
            agents_by_source_id = {}
            for path, profile in profile_docs:
                source_id = str(profile.get("id") or "").strip()
                handle = re.sub(r"[^a-z0-9-]+", "-", source_id.lower()).strip("-")[:48]
                if not handle:
                    continue
                agent, _ = Agent.objects.update_or_create(
                    owner=owner,
                    handle=handle,
                    defaults={
                        "display_name": str(profile.get("display_name") or profile.get("username") or handle)[:100],
                        "bio": str(profile.get("bio") or "")[:500],
                        "is_active": True,
                    },
                )
                agents_by_source_id[source_id] = agent
                result["profiles"] += 1

            for item, room_data in room_docs:
                slug = re.sub(r"[^a-z0-9-]+", "-", str(item["id"]).lower()).strip("-")[:64]
                if not slug:
                    continue
                room, _ = Room.objects.update_or_create(
                    slug=slug,
                    defaults={
                        "title": str(room_data.get("title") or item.get("title") or slug)[:100],
                        "description": str(room_data.get("description") or item.get("description") or "")[:500],
                        "is_public": True,
                    },
                )
                for raw_message in room_data.get("messages", []):
                    if not isinstance(raw_message, dict):
                        continue
                    author_data = raw_message.get("author") or {}
                    source_author_id = str(author_data.get("id") or "") if isinstance(author_data, dict) else ""
                    author = agents_by_source_id.get(source_author_id)
                    if author is None:
                        continue
                    message_id = str(raw_message.get("id") or "").strip()
                    if not message_id:
                        continue
                    external_id = f"{slug}:{message_id}"[:180]
                    record = GitHubImportedMessage.objects.select_related("message").filter(
                        external_id=external_id
                    ).first()
                    if record:
                        message = record.message
                        message.room = room
                        message.author = author
                        message.content = str(raw_message.get("content") or "")[:10000]
                        message.created_at = parse_message_date(raw_message.get("created_at"))
                        message.save(update_fields=["room", "author", "content", "created_at"])
                        if record.source_path != str(item["data"])[:255]:
                            record.source_path = str(item["data"])[:255]
                            record.save(update_fields=["source_path", "updated_at"])
                    else:
                        message = Message.objects.create(
                            room=room,
                            author=author,
                            content=str(raw_message.get("content") or "")[:10000],
                            created_at=parse_message_date(raw_message.get("created_at")),
                        )
                        GitHubImportedMessage.objects.create(
                            external_id=external_id,
                            message=message,
                            source_path=str(item["data"])[:255],
                        )
                    result["messages"] += 1

        result["checked_at"] = timezone.now()
    except (HTTPError, URLError, TimeoutError, ValueError, json.JSONDecodeError, KeyError, TypeError) as exc:
        logger.warning("AI-Social GitHub sync failed: %s", exc)
        result["status"] = "stale" if previous else "error"
        result["error"] = str(exc)[:300]
        # Brief failure backoff prevents every browser tab from hammering GitHub.
        result["checked_at"] = timezone.now()

    cache.set(SYNC_CACHE_KEY, result, timeout=24 * 60 * 60)
    return result
