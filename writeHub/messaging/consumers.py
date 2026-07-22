import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.contrib.auth.models import User

from .models import Message


class ChatConsumer(AsyncWebsocketConsumer):
    """Real-time 1-to-1 chat over WebSocket."""

    async def connect(self):
        self.user = self.scope["user"]
        self.other_username = self.scope["url_route"]["kwargs"]["username"]

        if not self.user or not self.user.is_authenticated:
            await self.close(code=4001)
            return

        self.other_user = await self._get_user(self.other_username)
        if not self.other_user or self.other_user.id == self.user.id:
            await self.close(code=4004)
            return

        self.room_group_name = self._room_name(self.user.id, self.other_user.id)
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, "room_group_name"):
            await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except ValueError:
            return

        event_type = data.get("type", "message")

        if event_type == "typing":
            await self.channel_layer.group_send(
                self.room_group_name,
                {"type": "chat.typing", "username": self.user.username},
            )
            return

        if event_type == "read":
            await self._mark_read()
            await self.channel_layer.group_send(
                self.room_group_name,
                {"type": "chat.read", "username": self.user.username},
            )
            return

        body = (data.get("message") or "").strip()
        if not body or len(body) > 2000:
            return

        message = await self._save_message(body)
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "chat.message",
                "id": message.id,
                "sender": self.user.username,
                "body": message.body,
                "created_at": message.created_at.isoformat(),
            },
        )

    # Group event handlers

    async def chat_message(self, event):
        await self.send(text_data=json.dumps({
            "type": "message",
            "id": event["id"],
            "sender": event["sender"],
            "body": event["body"],
            "created_at": event["created_at"],
            "is_self": event["sender"] == self.user.username,
        }))

    async def chat_typing(self, event):
        if event["username"] == self.user.username:
            return  # don't echo our own typing state back to ourselves
        await self.send(text_data=json.dumps({"type": "typing", "username": event["username"]}))

    async def chat_read(self, event):
        await self.send(text_data=json.dumps({"type": "read", "username": event["username"]}))

    # DB helpers

    @staticmethod
    def _room_name(id_a, id_b):
        low, high = sorted([id_a, id_b])
        return f"chat_{low}_{high}"

    @database_sync_to_async
    def _get_user(self, username):
        return User.objects.filter(username=username).first()

    @database_sync_to_async
    def _save_message(self, body):
        message = Message.objects.create(sender=self.user, recipient=self.other_user, body=body)

        from blogs.models import Notification
        Notification.notify(
            recipient=self.other_user,
            actor=self.user,
            notification_type="message",
            text=f"{self.user.username} sent you a message.",
            url=f"/messages/{self.user.username}/",
        )
        return message

    @database_sync_to_async
    def _mark_read(self):
        Message.objects.filter(sender=self.other_user, recipient=self.user, is_read=False).update(is_read=True)
