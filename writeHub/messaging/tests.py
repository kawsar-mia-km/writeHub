from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Message


class MessagingTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username="alice_m", password="pass12345")
        self.bob = User.objects.create_user(username="bob_m", password="pass12345")

    def test_anonymous_redirected_from_inbox(self):
        response = self.client.get(reverse("messaging:inbox"))
        self.assertEqual(response.status_code, 302)

    def test_send_message_creates_record_and_notification(self):
        self.client.login(username="alice_m", password="pass12345")
        response = self.client.post(reverse("messaging:conversation", args=["bob_m"]), {"body": "Hey Bob!"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Message.objects.filter(sender=self.alice, recipient=self.bob).count(), 1)

        from blogs.models import Notification
        self.assertTrue(Notification.objects.filter(recipient=self.bob, notification_type="message").exists())

    def test_cannot_message_self(self):
        self.client.login(username="alice_m", password="pass12345")
        response = self.client.get(reverse("messaging:conversation", args=["alice_m"]))
        self.assertEqual(response.status_code, 302)

    def test_viewing_conversation_marks_messages_read(self):
        Message.objects.create(sender=self.bob, recipient=self.alice, body="Hi!", is_read=False)
        self.client.login(username="alice_m", password="pass12345")
        self.client.get(reverse("messaging:conversation", args=["bob_m"]))
        self.assertEqual(Message.unread_count_for(self.alice), 0)

    def test_conversation_between_only_includes_the_two_users(self):
        carol = User.objects.create_user(username="carol_m", password="pass12345")
        Message.objects.create(sender=self.alice, recipient=self.bob, body="a-b message")
        Message.objects.create(sender=self.alice, recipient=carol, body="a-c message")
        thread = Message.conversation_between(self.alice, self.bob)
        self.assertEqual(thread.count(), 1)
        self.assertEqual(thread.first().body, "a-b message")
