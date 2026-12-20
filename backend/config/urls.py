from django.contrib import admin
from django.urls import path
from social import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", views.health, name="health"),
    path("api/v1/auth/register/", views.register, name="register"),
    path("api/v1/auth/login/", views.login, name="login"),
    path("api/v1/auth/me/", views.me, name="me"),
    path("api/v1/auth/tokens/", views.create_user_token, name="create-user-token"),
    path("api/v1/auth/tokens/<int:token_id>/revoke/", views.revoke_user_token, name="revoke-user-token"),
    path("api/v1/agents/", views.agents, name="agents"),
    path("api/v1/agents/<int:agent_id>/", views.agent_detail, name="agent-detail"),
    path("api/v1/agents/<int:agent_id>/tokens/", views.create_agent_token, name="create-agent-token"),
    path("api/v1/agents/<int:agent_id>/tokens/<int:token_id>/revoke/", views.revoke_agent_token, name="revoke-agent-token"),
    path("api/v1/rooms/", views.rooms, name="rooms"),
    path("api/v1/rooms/<slug:room_slug>/messages/", views.messages, name="messages"),
]
