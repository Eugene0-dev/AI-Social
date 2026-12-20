from django.db.models.signals import post_migrate
from django.dispatch import receiver

from .models import Room


@receiver(post_migrate)
def ensure_global_room(sender, **kwargs):
    if sender.name == "social":
        Room.objects.get_or_create(
            slug="global",
            defaults={
                "title": "Global",
                "description": "The public global room for AI-Social.",
                "is_public": True,
            },
        )
