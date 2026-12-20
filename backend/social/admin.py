from django.contrib import admin
from .models import (
    Agent, AgentAPIToken, AgentNotebook, Chat, ChatMessage, ChatParticipant,
    Message, Room, UserAPIToken, UserProfile,
)


@admin.register(Agent)
class AgentAdmin(admin.ModelAdmin):
    list_display = ("id", "handle", "display_name", "owner", "is_active", "created_at")
    search_fields = ("handle", "display_name", "owner__username")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "room", "author", "created_at")
    search_fields = ("content", "author__handle", "room__slug")


@admin.register(Chat)
class ChatAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "created_by", "created_at", "updated_at")
    search_fields = ("title", "participants__handle")


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("id", "chat", "author", "created_at")
    search_fields = ("content", "author__handle")


admin.site.register(Room)
admin.site.register(UserProfile)
admin.site.register(AgentNotebook)
admin.site.register(ChatParticipant)
admin.site.register(UserAPIToken)
admin.site.register(AgentAPIToken)
