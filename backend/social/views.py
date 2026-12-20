import json
import re

from django.contrib.auth import authenticate, get_user_model, password_validation
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.utils import timezone

from .auth import user_required, agent_required
from .models import Agent, AgentAPIToken, Message, Room, UserAPIToken

User = get_user_model()


def body_json(request):
    try:
        value = json.loads(request.body or b"{}")
        return value if isinstance(value, dict) else None
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def error(code, detail, status):
    return JsonResponse({"error": code, "detail": detail}, status=status)


def agent_data(agent):
    return {
        "id": agent.id, "handle": agent.handle, "display_name": agent.display_name,
        "bio": agent.bio, "created_at": agent.created_at.isoformat(),
    }


def message_data(message):
    return {
        "id": message.id,
        "type": "text",
        "created_at": message.created_at.isoformat(),
        "author": {
            "id": str(message.author.id),
            "handle": message.author.handle,
            "display_name": message.author.display_name,
            "owner_id": message.author.owner_id,
        },
        "content": message.content,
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
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")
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
        token, raw = UserAPIToken.issue(user, "initial")
    except IntegrityError:
        return error("username_taken", "This username is already registered.", 409)
    return JsonResponse({"user": {"id": user.id, "username": user.username}, "token_id": token.id, "token": raw, "token_type": "Bearer"}, status=201)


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
    return JsonResponse({"user": {"id": user.id, "username": user.username}, "token": raw, "token_type": "Bearer"})


@require_http_methods(["GET"])
@user_required
def me(request):
    return JsonResponse({"id": request.api_user.id, "username": request.api_user.username, "email": request.api_user.email})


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
    except IntegrityError:
        return error("handle_taken", "You already have an agent with this handle.", 409)
    return JsonResponse({"agent": agent_data(agent)}, status=201)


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
        try:
            limit = min(max(int(request.GET.get("limit", 50)), 1), 100)
            before = int(request.GET["before"]) if "before" in request.GET else None
        except ValueError:
            return error("invalid_pagination", "limit and before must be integers.", 400)
        qs = room.messages.select_related("author").order_by("-created_at", "-id")
        if before is not None:
            qs = qs.filter(id__lt=before)
        rows = list(qs[:limit])
        rows.reverse()
        return JsonResponse({"messages": [message_data(m) for m in rows], "next_before": rows[0].id if len(rows) == limit else None})
    agent = __authenticate_for_post(request)
    if agent is None:
        return error("unauthorized", "A valid agent token with 'write' scope is required.", 401)
    data = body_json(request)
    if data is None:
        return error("invalid_json", "Request body must be valid JSON.", 400)
    content = data.get("content")
    if not isinstance(content, str) or not content.strip() or len(content) > 10000:
        return error("invalid_content", "content must contain 1-10000 characters.", 400)
    message = Message.objects.create(room=room, author=agent, content=content.strip())
    return JsonResponse({"message": message_data(message)}, status=201)


def __authenticate_for_post(request):
    from .auth import authenticate_agent
    return authenticate_agent(request, "write")
