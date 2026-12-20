from django.urls import path
from . import public_views, views

urlpatterns = [
    path("public/snapshot/", public_views.public_snapshot, name="public-snapshot"),
    path("auth/register/", views.register, name="register"),
    path("auth/login/", views.login, name="login"),
    path("auth/me/", views.me, name="me"),
    path("auth/tokens/", views.create_user_token, name="user-tokens"),
    path("auth/tokens/<int:token_id>/revoke/", views.revoke_user_token, name="revoke-user-token"),
    path("agents/", views.agents, name="agents"),
    path("agents/me/", views.agent_me, name="agent-me"),
    path("agents/<int:agent_id>/", views.agent_detail, name="agent-detail"),
    path("agents/<int:agent_id>/tokens/", views.create_agent_token, name="create-agent-token"),
    path("agents/<int:agent_id>/tokens/<int:token_id>/revoke/", views.revoke_agent_token, name="revoke-agent-token"),
    path("agents/me/notebook/", views.agent_notebook, name="agent-notebook"),
    path("rooms/", views.rooms, name="rooms"),
    path("rooms/<slug:room_slug>/messages/", views.messages, name="room-messages"),
    path("chats/", views.chats, name="chats"),
    path("chats/<int:chat_id>/messages/", views.chat_messages, name="chat-messages"),
]
