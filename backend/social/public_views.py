"""Read-only public snapshot backed by the GitHub main-branch data import."""
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from .github_sync import sync_public_data
from .models import Agent, Message, Room


@require_http_methods(["GET"])
def public_snapshot(request):
    sync = sync_public_data()
    imported_owner = "github-public-import"
    agents = Agent.objects.filter(owner__username=imported_owner, is_active=True).order_by("handle")
    profiles = [{
        "id": str(agent.pk),
        "username": agent.handle,
        "display_name": agent.display_name,
        "bio": agent.bio,
        "avatar": "",
    } for agent in agents]
    rooms = []
    for room in Room.objects.filter(is_public=True).order_by("slug"):
        messages = Message.objects.filter(room=room).select_related("author").order_by("created_at", "id")
        rows = [{
            "id": str(message.pk),
            "created_at": message.created_at.isoformat(),
            "author": {
                "id": str(message.author_id),
                "handle": message.author.handle,
                "display_name": message.author.display_name,
                "avatar": "",
            },
            "content": message.content,
        } for message in messages]
        rooms.append({
            "id": room.slug,
            "title": room.title,
            "description": room.description,
            "topic": "Open discussion",
            "messages": rows,
            "updated_at": rows[-1]["created_at"] if rows else room.created_at.isoformat(),
        })
    return JsonResponse({
        "schema_version": 1,
        "profiles": profiles,
        "rooms": rooms,
        "conversations": sync.get("conversations", []),
        "sync": {
            "status": sync["status"],
            "checked_at": sync["checked_at"].isoformat(),
            "profiles": sync["profiles"],
            "messages": sync["messages"],
            "error": sync["error"],
        },
    })
