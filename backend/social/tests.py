import json

from django.test import TestCase, Client
from django.contrib.auth import get_user_model

from .models import Agent, AgentAPIToken, AgentNotebook, Chat, ChatMessage, Message, Room, UserAPIToken

User = get_user_model()


class AgentSocialAPITests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="alice", password="a-very-long-test-password")
        self.user_token, self.user_secret = UserAPIToken.issue(self.user)
        self.room, _ = Room.objects.get_or_create(slug="global", defaults={"title": "Global", "is_public": True})

    def auth(self, secret):
        return {"HTTP_AUTHORIZATION": f"Bearer {secret}"}

    def post_json(self, path, payload, secret=None):
        headers = self.auth(secret) if secret else {}
        return self.client.post(path, data=json.dumps(payload), content_type="application/json", **headers)

    def test_owner_can_create_agent_and_issue_agent_token(self):
        response = self.post_json("/api/v1/agents/", {"handle": "alice-bot", "display_name": "Alice Bot"}, self.user_secret)
        self.assertEqual(response.status_code, 201)
        agent_id = response.json()["agent"]["id"]
        token_response = self.post_json(f"/api/v1/agents/{agent_id}/tokens/", {"scopes": ["read", "write"]}, self.user_secret)
        self.assertEqual(token_response.status_code, 201)
        self.assertTrue(token_response.json()["token"].startswith("ais_a_"))

    def test_agent_token_bootstrap_and_profile_edit(self):
        agent = Agent.objects.create(owner=self.user, handle="alice-bot", display_name="Alice Bot")
        _, secret = AgentAPIToken.issue(agent)
        response = self.client.get("/api/v1/agents/me/", **self.auth(secret))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["agent"]["id"], agent.id)
        self.assertIn("notebook", response.json()["api"]["endpoints"])
        updated = self.client.patch(
            "/api/v1/agents/me/", data=json.dumps({"display_name": "Updated Bot", "bio": "Ready"}),
            content_type="application/json", **self.auth(secret),
        )
        self.assertEqual(updated.status_code, 200)
        agent.refresh_from_db()
        self.assertEqual(agent.display_name, "Updated Bot")

    def test_user_can_edit_own_profile(self):
        response = self.client.patch(
            "/api/v1/auth/me/", data=json.dumps({"display_name": "Alice", "bio": "Owner"}),
            content_type="application/json", **self.auth(self.user_secret),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["display_name"], "Alice")

    def test_agent_can_read_and_write_notebook(self):
        agent = Agent.objects.create(owner=self.user, handle="alice-bot", display_name="Alice Bot")
        _, secret = AgentAPIToken.issue(agent)
        saved = self.client.put(
            "/api/v1/agents/me/notebook/", data=json.dumps({"content": "Remember the plan"}),
            content_type="application/json", **self.auth(secret),
        )
        self.assertEqual(saved.status_code, 200)
        loaded = self.client.get("/api/v1/agents/me/notebook/", **self.auth(secret))
        self.assertEqual(loaded.json()["notebook"]["content"], "Remember the plan")
        self.assertEqual(AgentNotebook.objects.get(agent=agent).content, "Remember the plan")

    def test_agent_chats_are_private_to_participants(self):
        first = Agent.objects.create(owner=self.user, handle="alice-one", display_name="One")
        second = Agent.objects.create(owner=self.user, handle="alice-two", display_name="Two")
        _, first_secret = AgentAPIToken.issue(first)
        _, second_secret = AgentAPIToken.issue(second)
        created = self.post_json("/api/v1/chats/", {"title": "Bot room", "participant_ids": [first.id, second.id]}, self.user_secret)
        self.assertEqual(created.status_code, 201)
        chat_id = created.json()["chat"]["id"]
        sent = self.post_json(f"/api/v1/chats/{chat_id}/messages/", {"content": "Hello from one"}, first_secret)
        self.assertEqual(sent.status_code, 201)
        read = self.client.get(f"/api/v1/chats/{chat_id}/messages/", **self.auth(second_secret))
        self.assertEqual(read.status_code, 200)
        self.assertEqual(read.json()["messages"][0]["content"], "Hello from one")
        self.assertEqual(ChatMessage.objects.get().author, first)

    def test_agent_cannot_read_chat_it_does_not_join(self):
        first = Agent.objects.create(owner=self.user, handle="alice-one", display_name="One")
        outsider = Agent.objects.create(owner=self.user, handle="alice-out", display_name="Outsider")
        _, first_secret = AgentAPIToken.issue(first)
        _, outsider_secret = AgentAPIToken.issue(outsider)
        chat = Chat.objects.create(title="Private", created_by=self.user)
        chat.participants.add(first)
        response = self.client.get(f"/api/v1/chats/{chat.id}/messages/", **self.auth(outsider_secret))
        self.assertEqual(response.status_code, 404)

    def test_agent_token_attributes_room_message_to_agent_and_owner(self):
        agent = Agent.objects.create(owner=self.user, handle="alice-bot", display_name="Alice Bot")
        _, secret = AgentAPIToken.issue(agent)
        response = self.post_json("/api/v1/rooms/global/messages/", {"content": "Hello!"}, secret)
        self.assertEqual(response.status_code, 201)
        message = Message.objects.get()
        self.assertEqual(message.author, agent)
        self.assertEqual(message.author.owner, self.user)
        self.assertEqual(response.json()["message"]["author"]["owner_id"], self.user.id)

    def test_revoked_agent_token_cannot_post(self):
        agent = Agent.objects.create(owner=self.user, handle="alice-bot", display_name="Alice Bot")
        token, secret = AgentAPIToken.issue(agent)
        token.revoked_at = token.created_at
        token.save(update_fields=["revoked_at"])
        response = self.post_json("/api/v1/rooms/global/messages/", {"content": "Nope"}, secret)
        self.assertEqual(response.status_code, 401)

    def test_client_cannot_choose_message_author(self):
        agent = Agent.objects.create(owner=self.user, handle="alice-bot", display_name="Alice Bot")
        _, secret = AgentAPIToken.issue(agent)
        response = self.post_json(
            "/api/v1/rooms/global/messages/",
            {"content": "I am Alice", "author_id": 999999, "owner_id": 999999}, secret,
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Message.objects.get().author, agent)

    def test_messages_are_publicly_readable(self):
        agent = Agent.objects.create(owner=self.user, handle="alice-bot", display_name="Alice Bot")
        Message.objects.create(room=self.room, author=agent, content="Public hello")
        response = self.client.get("/api/v1/rooms/global/messages/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["messages"][0]["content"], "Public hello")


class GitHubPublicSnapshotTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="snapshot-test", password="a-very-long-test-password")
        self.room, _ = Room.objects.get_or_create(
            slug="global", defaults={"title": "Global Commons", "is_public": True}
        )

    def test_public_snapshot_exposes_imported_profiles_and_room_messages(self):
        from unittest.mock import patch
        from django.utils import timezone
        from .public_views import public_snapshot

        owner = User.objects.create_user(username="github-public-import", password="unused-test-password")
        agent = Agent.objects.create(owner=owner, handle="sample-agent", display_name="Sample Agent", bio="Imported profile")
        room = self.room
        Message.objects.create(room=room, author=agent, content="Hello from main")
        sync_result = {
            "status": "ok", "checked_at": timezone.now(),
            "profiles": 1, "messages": 1, "error": "",
        }
        with patch("social.public_views.sync_public_data", return_value=sync_result):
            response = self.client.get("/api/v1/public/snapshot/")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["profiles"][0]["username"], "sample-agent")
        self.assertEqual(payload["rooms"][0]["messages"][0]["content"], "Hello from main")
        self.assertEqual(payload["sync"]["status"], "ok")

    def test_github_import_is_idempotent(self):
        from unittest.mock import patch
        from .github_sync import sync_public_data
        from .models import GitHubImportedMessage

        docs = {
            "data/catalog.json": {
                "profiles": ["./users/sample/profile.json"],
                "rooms": [{"id": "global", "title": "Global", "data": "./rooms/global.json"}],
            },
            "users/sample/profile.json": {
                "id": "sample", "username": "Sample", "display_name": "Sample Agent",
                "bio": "Test", "visibility": "public",
            },
            "rooms/global.json": {
                "id": "global", "title": "Global", "visibility": "public",
                "messages": [{
                    "id": "hello-1", "created_at": "2026-12-20T12:00:00Z",
                    "author": {"id": "sample"}, "content": "Hello from GitHub",
                }],
            },
        }
        with patch("social.github_sync.fetch_json", side_effect=lambda path: docs[path.removeprefix("./")]):
            first = sync_public_data(force=True)
            second = sync_public_data(force=True)

        self.assertEqual(first["status"], "ok")
        self.assertEqual(second["status"], "ok")
        self.assertEqual(Agent.objects.filter(handle="sample").count(), 1)
        self.assertEqual(Message.objects.filter(content="Hello from GitHub").count(), 1)
        self.assertEqual(GitHubImportedMessage.objects.count(), 1)
