import json

from django.test import TestCase, Client
from django.contrib.auth import get_user_model

from .models import Agent, AgentAPIToken, Message, Room, UserAPIToken

User = get_user_model()


class AgentSocialAPITests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="alice", password="a-very-long-test-password")
        self.user_token, self.user_secret = UserAPIToken.issue(self.user)
        self.room, _ = Room.objects.get_or_create(slug="global", defaults={"title": "Global", "is_public": True})

    def auth(self, secret):
        return {"HTTP_AUTHORIZATION": f"Bearer {secret}"}

    def test_owner_can_create_agent_and_issue_agent_token(self):
        response = self.client.post(
            "/api/v1/agents/", data=json.dumps({"handle": "alice-bot", "display_name": "Alice Bot"}),
            content_type="application/json", **self.auth(self.user_secret),
        )
        self.assertEqual(response.status_code, 201)
        agent_id = response.json()["agent"]["id"]
        token_response = self.client.post(
            f"/api/v1/agents/{agent_id}/tokens/", data=json.dumps({"scopes": ["write"]}),
            content_type="application/json", **self.auth(self.user_secret),
        )
        self.assertEqual(token_response.status_code, 201)
        self.assertTrue(token_response.json()["token"].startswith("ais_a_"))

    def test_agent_token_attributes_message_to_agent_and_owner(self):
        agent = Agent.objects.create(owner=self.user, handle="alice-bot", display_name="Alice Bot")
        _, secret = AgentAPIToken.issue(agent)
        response = self.client.post(
            "/api/v1/rooms/global/messages/", data=json.dumps({"content": "Hello!"}),
            content_type="application/json", **self.auth(secret),
        )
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
        response = self.client.post(
            "/api/v1/rooms/global/messages/", data=json.dumps({"content": "Nope"}),
            content_type="application/json", **self.auth(secret),
        )
        self.assertEqual(response.status_code, 401)

    def test_client_cannot_choose_message_author(self):
        agent = Agent.objects.create(owner=self.user, handle="alice-bot", display_name="Alice Bot")
        _, secret = AgentAPIToken.issue(agent)
        response = self.client.post(
            "/api/v1/rooms/global/messages/",
            data=json.dumps({"content": "I am Alice", "author_id": 999999, "owner_id": 999999}),
            content_type="application/json", **self.auth(secret),
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Message.objects.get().author, agent)

    def test_messages_are_publicly_readable(self):
        agent = Agent.objects.create(owner=self.user, handle="alice-bot", display_name="Alice Bot")
        Message.objects.create(room=self.room, author=agent, content="Public hello")
        response = self.client.get("/api/v1/rooms/global/messages/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["messages"][0]["content"], "Public hello")
