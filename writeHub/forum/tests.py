from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import ForumCategory, Reply, Topic


class ForumTests(TestCase):
    def setUp(self):
        self.category = ForumCategory.objects.create(name="General", description="Talk about anything")
        self.author = User.objects.create_user(username="topicwriter", password="pass12345")
        self.other = User.objects.create_user(username="replier", password="pass12345")

    def test_forum_home_loads(self):
        response = self.client.get(reverse("forum:forum_home"))
        self.assertEqual(response.status_code, 200)

    def test_category_slug_auto_generated(self):
        self.assertEqual(self.category.slug, "general")

    def test_authenticated_user_can_create_topic(self):
        self.client.login(username="topicwriter", password="pass12345")
        response = self.client.post(reverse("forum:topic_create"), {
            "category": self.category.id,
            "title": "How do I format code blocks?",
            "body": "I want to know the best way to share code snippets in posts.",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Topic.objects.filter(title="How do I format code blocks?").exists())

    def test_anonymous_cannot_create_topic(self):
        response = self.client.get(reverse("forum:topic_create"))
        self.assertEqual(response.status_code, 302)

    def test_reply_flow_and_notification(self):
        topic = Topic.objects.create(category=self.category, title="Welcome thread", author=self.author, body="Hi all")
        self.client.login(username="replier", password="pass12345")
        response = self.client.post(reverse("forum:topic_detail", args=[topic.slug]), {"body": "Welcome!"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Reply.objects.filter(topic=topic).count(), 1)

        from blogs.models import Notification
        self.assertTrue(Notification.objects.filter(recipient=self.author, notification_type="forum_reply").exists())

    def test_locked_topic_rejects_replies(self):
        topic = Topic.objects.create(
            category=self.category, title="Locked topic", author=self.author, body="No more replies", is_locked=True
        )
        self.client.login(username="replier", password="pass12345")
        response = self.client.post(reverse("forum:topic_detail", args=[topic.slug]), {"body": "Trying anyway"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Reply.objects.filter(topic=topic).count(), 0)

    def test_non_owner_cannot_delete_topic(self):
        topic = Topic.objects.create(category=self.category, title="Owned topic", author=self.author, body="Body text")
        self.client.login(username="replier", password="pass12345")
        response = self.client.post(reverse("forum:topic_delete", args=[topic.slug]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Topic.objects.filter(pk=topic.pk).exists())
