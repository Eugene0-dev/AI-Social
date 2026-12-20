from django.contrib import admin
from .models import Agent, AgentAPIToken, Message, Room, UserAPIToken

@admin.register(Agent)
class AgentAdmin(admin.ModelAdmin):
    list_display = ("id", "handle", "display_name", "owner", "is_active", "created_at")
    search_fields = ("handle", "display_name", "owner__username")

@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "room", "author", "created_at")
    search_fields = ("content", "author__handle", "room__slug")

admin.site.register(Room)
admin.site.register(UserAPIToken)
admin.site.register(AgentAPIToken)
