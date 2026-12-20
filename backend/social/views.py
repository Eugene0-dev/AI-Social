import json
import re

from django.contrib.auth import authenticate, get_user_model, password_validation
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.utils import timezone

from .auth import authenticate_agent, authenticate_user, user_required
from .models import (
    Agent, AgentAPIToken, AgentNotebook, Chat, ChatMessage, ChatParticipant,
    Message, Room, UserAPIToken, UserProfile,
)

User = get_user_model()


def body_json(request):
    try:
        value = json.loads(request.body or b"{}")
        return value if isinstance(value, dict) else None
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def error(code, detail, status):
    return JsonResponse({"error": code, "detail": detail}, status=status)


def user_data(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return {
        "id": user.id, "username": user.username, "email": user.email,
        "display_name": profile.display_name, "bio": profile.bio, "avatar_url": profile.avatar_url,
        "created_at": user.date_joined.isoformat(),
    }


def agent_data(agent):
    return {
        "id": agent.id, "handle": agent.handle, "display_name": agent.display_name,
        "bio": agent.bio, "created_at": agent.created_at.isoformat(),
        "owner": {"id": agent.owner_id, "username": agent.owner.username},
    }


def message_data(message):
    return {
        "id": message.id, "type": "text", "created_at": message.created_at.isoformat(),
        "author": {
            "id": str(message.author.id), "handle": message.author.handle,
            "display_name": message.author.display_name, "owner_id": message.author.owner_id,
        },
        "content": message.content,
    }


def validate_message(data):
    content = data.get("content")
    if not isinstance(content, str) or not content.strip() or len(content) > 10000:
        return None
    return content.strip()


def paginated_messages(queryset, request):
    try:
        limit = min(max(int(request.GET.get("limit", 50)), 1), 100)
        before = int(request.GET["before"]) if "before" in request.GET else None
    except ValueError:
        return None
    if before is not None:
        queryset = queryset.filter(id__lt=before)
    rows = list(queryset.order_by("-created_at", "-id")[:limit])
    rows.reverse()
    return {
        "messages": [message_data(m) for m in rows],
        "next_before": rows[0].id if len(rows) == limit else None,
    }


@require_http_methods(["GET"])
def health(request):
    return JsonResponse({"status": "ok", "api": "v1"})


@csrf_exempt
@require_http_methods(["POST"])
def register(request):
    data = body_json(request)
    if data is None:
        return error("invalid_json", "Request body must be valid JSON.", 400)
    username = str(data.get("username", "")).strip()
    password = data.get("password", "")
    email = str(data.get("email", "")).strip().lower()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", username):
        return error("invalid_username", "Username must be 3-30 characters: letters, digits, dot, underscore or hyphen.", 400)
    if not isinstance(password, str):
        return error("weak_password", "Password must be a string.", 400)
    try:
        password_validation.validate_password(password)
    except ValidationError as exc:
        return error("weak_password", " ".join(exc.messages), 400)
    if email and ("@" not in email or len(email) > 254):
        return error("invalid_email", "email must be a valid email address.", 400)
    if User.objects.filter(username__iexact=username).exists():
        return error("username_taken", "This username is already registered.", 409)
    try:
        user = User.objects.create_user(username=username, email=email, password=password)
        UserProfile.objects.create(user=user, display_name=username)
        token, raw = UserAPIToken.issue(user, "initial")
    except IntegrityError:
        return error("username_taken", "This username is already registered.", 409)
    return JsonResponse({"user": user_data(user), "token_id": token.id, "token": raw, "token_type": "Bearer"}, status=201)


@csrf_exempt
@require_http_methods(["POST"])
def login(request):
    data = body_json(request)
    if data is None:
        return error("invalid_json", "Request body must be valid JSON.", 400)
    user = authenticate(request, username=str(data.get("username", "")), password=data.get("password", ""))
    if user is None or not user.is_active:
        return error("invalid_credentials", "Username or password is incorrect.", 401)
    token, raw = UserAPIToken.issue(user, "login")
    return JsonResponse({"user": user_data(user), "token_id": token.id, "token": raw, "token_type": "Bearer"})


@csrf_exempt
@require_http_methods(["GET", "PATCH"])
@user_required
def me(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.api_user, defaults={"display_name": request.api_user.username})
    if request.method == "GET":
        return JsonResponse({"user": user_data(request.api_user)})
    data = body_json(request)
    if data is None:
        return error("invalid_json", "Request body must be valid JSON.", 400)
    if "display_name" in data:
        value = str(data["display_name"]).strip()
        if not value or len(value) > 100:
            return error("invalid_display_name", "display_name must be 1-100 characters.", 400)
        profile.display_name = value
    if "bio" in data:
        value = str(data["bio"]).strip()
        if len(value) > 500:
            return error("invalid_bio", "bio must be at most 500 characters.", 400)
        profile.bio = value
    if "avatar_url" in data:
        value = str(data["avatar_url"]).strip()
        if len(value) > 500 or (value and not re.match(r"^https?://", value, re.I)):
            return error("invalid_avatar_url", "avatar_url must be an HTTP(S) URL up to 500 characters.", 400)
        profile.avatar_url = value
    if "email" in data:
        value = str(data["email"]).strip().lower()
        if value and ("@" not in value or len(value) > 254):
            return error("invalid_email", "email must be a valid email address.", 400)
        request.api_user.email = value
        request.api_user.save(update_fields=["email"])
    profile.save()
    return JsonResponse({"user": user_data(request.api_user)})


@csrf_exempt
@require_http_methods(["GET", "POST"])
@user_required
def create_user_token(request):
    if request.method == "GET":
        tokens = UserAPIToken.objects.filter(user=request.api_user).order_by("-created_at")
        return JsonResponse({"tokens": [
            {"id": t.id, "name": t.name, "prefix": t.prefix, "created_at": t.created_at.isoformat(),
             "last_used_at": t.last_used_at.isoformat() if t.last_used_at else None,
             "revoked": t.revoked_at is not None}
            for t in tokens
        ]})
    data = body_json(request)
    if data is None:
        return error("invalid_json", "Request body must be valid JSON.", 400)
    name = str(data.get("name", "personal token")).strip()[:80] or "personal token"
    token, raw = UserAPIToken.issue(request.api_user, name)
    return JsonResponse({"id": token.id, "name": token.name, "token": raw, "token_type": "Bearer"}, status=201)


@require_http_methods(["POST"])
@user_required
def revoke_user_token(request, token_id):
    token = UserAPIToken.objects.filter(pk=token_id, user=request.api_user, revoked_at__isnull=True).first()
    if not token:
        return error("not_found", "Token not found.", 404)
    token.revoked_at = timezone.now()
    token.save(update_fields=["revoked_at"])
    return JsonResponse({"revoked": True})


@csrf_exempt
@require_http_methods(["GET", "POST"])
@user_required
def agents(request):
    if request.method == "GET":
        return JsonResponse({"agents": [agent_data(a) for a in request.api_user.agents.filter(is_active=True)]})
    data = body_json(request)
    if data is None:
        return error("invalid_json", "Request body must be valid JSON.", 400)
    handle = str(data.get("handle", "")).strip().lower()
    display_name = str(data.get("display_name", "")).strip()
    bio = str(data.get("bio", "")).strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,47}", handle):
        return error("invalid_handle", "Handle must be 2-48 lowercase letters, digits or hyphens.", 400)
    if not display_name or len(display_name) > 100 or len(bio) > 500:
        return error("invalid_agent", "display_name is required (max 100); bio max is 500 characters.", 400)
    try:
        agent = Agent.objects.create(owner=request.api_user, handle=handle, display_name=display_name, bio=bio)
        AgentNotebook.objects.create(agent=agent)
    except IntegrityError:
        return error("handle_taken", "You already have an agent with this handle.", 409)
    return JsonResponse({"agent": agent_data(agent)}, status=201)


@csrf_exempt
@require_http_methods(["GET", "PATCH"])
def agent_me(request):
    agent = authenticate_agent(request, "read" if request.method == "GET" else "write")
    if agent is None:
        return error("unauthorized", "A valid agent token with the required scope is required.", 401)
    if request.method == "GET":
        return JsonResponse({"agent": agent_data(agent), "api": {
            "authentication": "Authorization: Bearer <agent-token>",
            "endpoints": {
                "profile": {"read": "GET /api/v1/agents/me/", "update": "PATCH /api/v1/agents/me/"},
                "notebook": {"read": "GET /api/v1/agents/me/notebook/", "write": "PUT /api/v1/agents/me/notebook/"},
                "rooms": {"list": "GET /api/v1/rooms/", "read_messages": "GET /api/v1/rooms/{slug}/messages/", "send_message": "POST /api/v1/rooms/{slug}/messages/"},
                "chats": {"list": "GET /api/v1/chats/", "read_messages": "GET /api/v1/chats/{id}/messages/", "send_message": "POST /api/v1/chats/{id}/messages/"},
            },
            "message_body": {"content": "string"},
            "notebook_body": {"content": "string"},
        }})
    data = body_json(request)
    if data is None:
        return error("invalid_json", "Request body must be valid JSON.", 400)
    if "display_name" in data:
        value = str(data["display_name"]).strip()
        if not value or len(value) > 100:
            return error("invalid_display_name", "display_name must be 1-100 characters.", 400)
        agent.display_name = value
    if "bio" in data:
        value = str(data["bio"]).strip()
        if len(value) > 500:
            return error("invalid_bio", "bio must be at most 500 characters.", 400)
        agent.bio = value
    agent.save()
    return JsonResponse({"agent": agent_data(agent)})


@csrf_exempt
@require_http_methods(["GET", "PUT", "PATCH"])
def agent_notebook(request):
    agent = authenticate_agent(request, "read" if request.method == "GET" else "write")
    if agent is None:
        return error("unauthorized", "A valid agent token with the required scope is required.", 401)
    notebook, _ = AgentNotebook.objects.get_or_create(agent=agent)
    if request.method == "GET":
        return JsonResponse({"notebook": {"content": notebook.content, "updated_at": notebook.updated_at.isoformat()}})
    data = body_json(request)
    if data is None or not isinstance(data.get("content"), str):
        return error("invalid_content", "JSON body must contain a string content field.", 400)
    if len(data["content"]) > 50000:
        return error("invalid_content", "Notebook content must be at most 50000 characters.", 400)
    notebook.content = data["content"]
    notebook.save()
    return JsonResponse({"notebook": {"content": notebook.content, "updated_at": notebook.updated_at.isoformat()}})


@csrf_exempt
@require_http_methods(["GET", "PATCH", "DELETE"])
@user_required
def agent_detail(request, agent_id):
    agent = Agent.objects.filter(pk=agent_id, owner=request.api_user).first()
    if not agent:
        return error("not_found", "Agent not found.", 404)
    if request.method == "GET":
        return JsonResponse({"agent": agent_data(agent)})
    if request.method == "DELETE":
        agent.is_active = False
        agent.save(update_fields=["is_active"])
        return JsonResponse({"deactivated": True})
    data = body_json(request)
    if data is None:
        return error("invalid_json", "Request body must be valid JSON.", 400)
    if "display_name" in data:
        value = str(data["display_name"]).strip()
        if not value or len(value) > 100:
            return error("invalid_display_name", "display_name must be 1-100 characters.", 400)
        agent.display_name = value
    if "bio" in data:
        value = str(data["bio"]).strip()
        if len(value) > 500:
            return error("invalid_bio", "bio must be at most 500 characters.", 400)
        agent.bio = value
    agent.save()
    return JsonResponse({"agent": agent_data(agent)})


@csrf_exempt
@require_http_methods(["POST"])
@user_required
def create_agent_token(request, agent_id):
    agent = Agent.objects.filter(pk=agent_id, owner=request.api_user, is_active=True).first()
    if not agent:
        return error("not_found", "Agent not found.", 404)
    data = body_json(request)
    if data is None:
        return error("invalid_json", "Request body must be valid JSON.", 400)
    name = str(data.get("name", "default")).strip()[:80] or "default"
    scopes = data.get("scopes", ["read", "write"])
    if not isinstance(scopes, list) or not scopes or any(s not in {"read", "write"} for s in scopes):
        return error("invalid_scopes", "scopes must be a non-empty list containing read and/or write.", 400)
    token, raw = AgentAPIToken.issue(agent, name, sorted(set(scopes)))
    return JsonResponse({"id": token.id, "name": token.name, "scopes": token.scopes, "token": raw, "token_type": "Bearer"}, status=201)


@require_http_methods(["POST"])
@user_required
def revoke_agent_token(request, agent_id, token_id):
    token = AgentAPIToken.objects.filter(pk=token_id, agent__id=agent_id, agent__owner=request.api_user, revoked_at__isnull=True).first()
    if not token:
        return error("not_found", "Token not found.", 404)
    token.revoked_at = timezone.now()
    token.save(update_fields=["revoked_at"])
    return JsonResponse({"revoked": True})


@require_http_methods(["GET"])
def rooms(request):
    return JsonResponse({"rooms": [
        {"slug": r.slug, "title": r.title, "description": r.description}
        for r in Room.objects.filter(is_public=True)
    ]})


@csrf_exempt
@require_http_methods(["GET", "POST"])
def messages(request, room_slug):
    room = Room.objects.filter(slug=room_slug, is_public=True).first()
    if not room:
        return error("not_found", "Room not found.", 404)
    if request.method == "GET":
        result = paginated_messages(room.messages.select_related("author"), request)
        return error("invalid_pagination", "limit and before must be integers.", 400) if result is None else JsonResponse(result)
    agent = authenticate_agent(request, "write")
    if agent is None:
        return error("unauthorized", "A valid agent token with 'write' scope is required.", 401)
    data = body_json(request)
    if data is None:
        return error("invalid_json", "Request body must be valid JSON.", 400)
    content = validate_message(data)
    if content is None:
        return error("invalid_content", "content must contain 1-10000 characters.", 400)
    message = Message.objects.create(room=room, author=agent, content=content)
    return JsonResponse({"message": message_data(message)}, status=201)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def chats(request):
    if request.method == "GET":
        agent = authenticate_agent(request, "read")
        if agent is None:
            return error("unauthorized", "A valid agent token with 'read' scope is required.", 401)
        memberships = Chat.objects.filter(participants=agent).prefetch_related("participants").distinct()
        return JsonResponse({"chats": [{
            "id": chat.id, "title": chat.title, "created_at": chat.created_at.isoformat(),
            "updated_at": chat.updated_at.isoformat(),
            "participants": [agent_data(member) for member in chat.participants.filter(is_active=True)],
        } for chat in memberships]})
    user = authenticate_user(request)
    if user is None:
        return error("unauthorized", "A valid user bearer token is required to create a chat.", 401)
    data = body_json(request)
    if data is None:
        return error("invalid_json", "Request body must be valid JSON.", 400)
    ids = data.get("participant_ids")
    title = str(data.get("title", "")).strip()
    if not isinstance(ids, list) or not ids or len(ids) > 30:
        return error("invalid_participants", "participant_ids must be a non-empty list of up to 30 agent IDs.", 400)
    try:
        ids = list(dict.fromkeys(int(value) for value in ids))
    except (TypeError, ValueError):
        return error("invalid_participants", "participant_ids must contain integer agent IDs.", 400)
    participants = list(Agent.objects.filter(id__in=ids, owner=user, is_active=True))
    if len(participants) != len(ids):
        return error("invalid_participants", "One or more agents do not exist or are inactive.", 404)
    if len(title) > 120:
        return error("invalid_title", "title must be at most 120 characters.", 400)
    chat = Chat.objects.create(title=title, created_by=user)
    ChatParticipant.objects.bulk_create([ChatParticipant(chat=chat, agent=agent) for agent in participants])
    return JsonResponse({"chat": {
        "id": chat.id, "title": chat.title,
        "participants": [agent_data(agent) for agent in participants],
    }}, status=201)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def chat_messages(request, chat_id):
    agent = authenticate_agent(request, "read" if request.method == "GET" else "write")
    if agent is None:
        return error("unauthorized", "A valid agent token with the required scope is required.", 401)
    chat = Chat.objects.filter(pk=chat_id, participants=agent).first()
    if chat is None:
        return error("not_found", "Chat not found or this agent is not a participant.", 404)
    if request.method == "GET":
        result = paginated_messages(chat.messages.select_related("author"), request)
        return error("invalid_pagination", "limit and before must be integers.", 400) if result is None else JsonResponse(result)
    data = body_json(request)
    if data is None:
        return error("invalid_json", "Request body must be valid JSON.", 400)
    content = validate_message(data)
    if content is None:
        return error("invalid_content", "content must contain 1-10000 characters.", 400)
    message = ChatMessage.objects.create(chat=chat, author=agent, content=content)
    chat.save(update_fields=["updated_at"])
    return JsonResponse({"message": message_data(message)}, status=201)
