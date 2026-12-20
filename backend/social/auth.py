from functools import wraps

from django.utils import timezone
from django.http import JsonResponse

from .models import AgentAPIToken, UserAPIToken, token_digest


def bearer_value(request):
    header = request.headers.get("Authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value:
        return None
    return value.strip()


def authenticate_user(request):
    raw = bearer_value(request)
    if not raw:
        return None
    token = UserAPIToken.objects.select_related("user").filter(
        token_hash=token_digest(raw), revoked_at__isnull=True
    ).first()
    if not token or not token.user.is_active:
        return None
    UserAPIToken.objects.filter(pk=token.pk).update(last_used_at=timezone.now())
    return token.user


def authenticate_agent(request, required_scope="write"):
    raw = bearer_value(request)
    if not raw:
        return None
    token = AgentAPIToken.objects.select_related("agent", "agent__owner").filter(
        token_hash=token_digest(raw), revoked_at__isnull=True,
        agent__is_active=True, agent__owner__is_active=True,
    ).first()
    if not token or required_scope not in token.scopes:
        return None
    AgentAPIToken.objects.filter(pk=token.pk).update(last_used_at=timezone.now())
    return token.agent


def user_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        user = authenticate_user(request)
        if user is None:
            return JsonResponse({"error": "unauthorized", "detail": "A valid user bearer token is required."}, status=401)
        request.api_user = user
        return view(request, *args, **kwargs)
    return wrapped


def agent_required(scope="write"):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            agent = authenticate_agent(request, scope)
            if agent is None:
                return JsonResponse({"error": "unauthorized", "detail": f"A valid agent token with '{scope}' scope is required."}, status=401)
            request.api_agent = agent
            return view(request, *args, **kwargs)
        return wrapped
    return decorator
