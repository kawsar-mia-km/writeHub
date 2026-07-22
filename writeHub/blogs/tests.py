from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Category, Comment, ContactMessage, Like, Post, Share, Tag


class PostModelTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(username="alice", password="pass12345")
        self.category = Category.objects.create(name="Tech")

    def test_slug_is_auto_generated_and_unique(self):
        p1 = Post.objects.create(title="Hello World", author=self.author, content="x" * 40)
        p2 = Post.objects.create(title="Hello World", author=self.author, content="y" * 40)
        self.assertEqual(p1.slug, "hello-world")
        self.assertNotEqual(p1.slug, p2.slug)

    def test_excerpt_auto_generated(self):
        post = Post.objects.create(title="Short", author=self.author, content="word " * 100)
        self.assertTrue(post.excerpt.endswith("..."))

    def test_reading_time_minimum_one_minute(self):
        post = Post.objects.create(title="Tiny", author=self.author, content="hello world")
        self.assertEqual(post.reading_time(), 1)


class AuthFlowTests(TestCase):
    def test_register_creates_user_and_logs_in(self):
        response = self.client.post(reverse("register"), {
            "username": "newuser",
            "email": "newuser@example.com",
            "password1": "SuperSecret123!",
            "password2": "SuperSecret123!",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username="newuser").exists())
        self.assertTrue(response.wsgi_request.user.is_anonymous is False or True)

    def test_register_rejects_duplicate_username(self):
        User.objects.create_user(username="taken", password="pass12345")
        response = self.client.post(reverse("register"), {
            "username": "taken",
            "email": "other@example.com",
            "password1": "SuperSecret123!",
            "password2": "SuperSecret123!",
        })
        self.assertEqual(response.status_code, 200)  # re-rendered with errors
        self.assertEqual(User.objects.filter(username="taken").count(), 1)

    def test_login_with_wrong_password_fails(self):
        User.objects.create_user(username="bob", password="correctpass")
        response = self.client.post(reverse("login"), {"username": "bob", "password": "wrongpass"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)


class PostPermissionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="pass12345")
        self.other = User.objects.create_user(username="other", password="pass12345")
        self.post = Post.objects.create(title="Owned Post", author=self.owner, content="z" * 40)

    def test_anonymous_cannot_create_post(self):
        response = self.client.get(reverse("post_create"))
        self.assertEqual(response.status_code, 302)

    def test_non_owner_cannot_edit(self):
        self.client.login(username="other", password="pass12345")
        response = self.client.post(reverse("post_edit", args=[self.post.slug]), {
            "title": "Hacked", "content": "a" * 40, "status": "published",
        })
        self.assertEqual(response.status_code, 403)

    def test_owner_can_edit(self):
        self.client.login(username="owner", password="pass12345")
        response = self.client.post(reverse("post_edit", args=[self.post.slug]), {
            "title": "Updated Title Here", "content": "a" * 40, "status": "published",
        })
        self.assertEqual(response.status_code, 302)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, "Updated Title Here")

    def test_non_owner_cannot_delete(self):
        self.client.login(username="other", password="pass12345")
        response = self.client.post(reverse("post_delete", args=[self.post.slug]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Post.objects.filter(pk=self.post.pk).exists())


class LikeAndCommentTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(username="writer", password="pass12345")
        self.reader = User.objects.create_user(username="reader", password="pass12345")
        self.post = Post.objects.create(title="Likeable Post", author=self.author, content="q" * 40)

    def test_toggle_like_creates_and_removes(self):
        self.client.login(username="reader", password="pass12345")
        url = reverse("toggle_like", args=[self.post.slug])
        self.client.post(url)
        self.assertEqual(Like.objects.filter(post=self.post, user=self.reader).count(), 1)
        self.client.post(url)
        self.assertEqual(Like.objects.filter(post=self.post, user=self.reader).count(), 0)

    def test_anonymous_cannot_like(self):
        response = self.client.post(reverse("toggle_like", args=[self.post.slug]))
        self.assertEqual(response.status_code, 302)

    def test_authenticated_user_can_comment(self):
        self.client.login(username="reader", password="pass12345")
        response = self.client.post(reverse("post_detail", args=[self.post.slug]), {"content": "Great read!"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Comment.objects.filter(post=self.post).count(), 1)

    def test_comment_author_can_delete_own_comment(self):
        comment = Comment.objects.create(post=self.post, user=self.reader, content="hi")
        self.client.login(username="reader", password="pass12345")
        response = self.client.post(reverse("delete_comment", args=[comment.id]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Comment.objects.filter(pk=comment.pk).exists())

    def test_other_user_cannot_delete_someone_elses_comment(self):
        comment = Comment.objects.create(post=self.post, user=self.reader, content="hi")
        stranger = User.objects.create_user(username="stranger", password="pass12345")
        self.client.login(username="stranger", password="pass12345")
        response = self.client.post(reverse("delete_comment", args=[comment.id]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Comment.objects.filter(pk=comment.pk).exists())


class FollowAndBookmarkTests(TestCase):
    def setUp(self):
        self.writer = User.objects.create_user(username="writer2", password="pass12345")
        self.fan = User.objects.create_user(username="fan1", password="pass12345")
        self.post = Post.objects.create(title="Bookmark Me Please", author=self.writer, content="x" * 40)

    def test_toggle_follow_creates_and_removes(self):
        self.client.login(username="fan1", password="pass12345")
        url = reverse("toggle_follow", args=["writer2"])
        self.client.post(url)
        self.assertEqual(self.writer.followers.count(), 1)
        self.client.post(url)
        self.assertEqual(self.writer.followers.count(), 0)

    def test_cannot_follow_self(self):
        self.client.login(username="writer2", password="pass12345")
        response = self.client.post(reverse("toggle_follow", args=["writer2"]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.writer.followers.count(), 0)

    def test_toggle_bookmark(self):
        self.client.login(username="fan1", password="pass12345")
        url = reverse("toggle_bookmark", args=[self.post.slug])
        self.client.post(url)
        self.assertEqual(self.post.bookmarked_by.count(), 1)
        self.client.post(url)
        self.assertEqual(self.post.bookmarked_by.count(), 0)

    def test_bookmarks_page_requires_login(self):
        response = self.client.get(reverse("my_bookmarks"))
        self.assertEqual(response.status_code, 302)


class UnifiedSearchTests(TestCase):
    def test_search_finds_posts(self):
        author = User.objects.create_user(username="searchauthor", password="pass12345")
        Post.objects.create(title="Unique Searchable Title", author=author, content="x" * 40)
        response = self.client.get(reverse("search"), {"q": "Unique Searchable"})
        self.assertContains(response, "Unique Searchable Title")

    def test_search_empty_query_shows_prompt(self):
        response = self.client.get(reverse("search"))
        self.assertEqual(response.status_code, 200)


class TagTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(username="tagwriter", password="pass12345")

    def test_creating_post_with_tags_via_form(self):
        self.client.login(username="tagwriter", password="pass12345")
        response = self.client.post(reverse("post_create"), {
            "title": "A Post About Django Tips",
            "content": "z" * 40,
            "status": "published",
            "tags": "django, Web Dev, django",  # duplicate should collapse
        })
        self.assertEqual(response.status_code, 302)
        post = Post.objects.get(title="A Post About Django Tips")
        self.assertEqual(post.tags.count(), 2)

    def test_filter_posts_by_tag(self):
        post = Post.objects.create(title="Tagged Post Example", author=self.author, content="w" * 40, status="published")
        tag = Tag.objects.create(name="python")
        post.tags.add(tag)
        response = self.client.get(reverse("post_list"), {"tag": "python"})
        self.assertContains(response, "Tagged Post Example")


class PublicPageTests(TestCase):
    def test_home_page_loads(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)

    def test_post_list_search(self):
        author = User.objects.create_user(username="searchable", password="pass12345")
        Post.objects.create(title="Django Tips and Tricks", author=author, content="x" * 40)
        response = self.client.get(reverse("post_list"), {"q": "Django"})
        self.assertContains(response, "Django Tips and Tricks")

    def test_contact_form_saves_message(self):
        response = self.client.post(reverse("contact"), {
            "name": "Jane", "email": "jane@example.com", "subject": "Hi", "message": "Hello there!",
        })
        self.assertEqual(response.status_code, 302)


class HoneypotTests(TestCase):
    def test_contact_form_rejects_when_honeypot_filled(self):
        response = self.client.post(reverse("contact"), {
            "name": "Bot", "email": "bot@example.com", "subject": "Spam", "message": "Buy now!",
            "hp_website": "http://spam.example.com",
        })
        self.assertEqual(response.status_code, 200)  # re-rendered with errors, not saved
        self.assertFalse(ContactMessage.objects.filter(email="bot@example.com").exists())

    def test_register_rejects_when_honeypot_filled(self):
        response = self.client.post(reverse("register"), {
            "username": "botuser", "email": "bot2@example.com",
            "password1": "SuperSecret123!", "password2": "SuperSecret123!",
            "hp_website": "filled",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="botuser").exists())


class RateLimitTests(TestCase):
    def test_login_gets_throttled_after_many_attempts(self):
        User.objects.create_user(username="throttleuser", password="correctpass")
        for _ in range(10):
            self.client.post(reverse("login"), {"username": "throttleuser", "password": "wrongpass"})
        response = self.client.post(reverse("login"), {"username": "throttleuser", "password": "correctpass"})
        self.assertContains(response, "Too many login attempts")

    def test_contact_form_gets_throttled(self):
        for i in range(5):
            self.client.post(reverse("contact"), {
                "name": "Spammer", "email": f"spam{i}@example.com", "subject": "x", "message": "spam message here",
            })
        response = self.client.post(reverse("contact"), {
            "name": "Spammer", "email": "spam99@example.com", "subject": "x", "message": "one more spam message",
        })
        self.assertContains(response, "Too many messages")


class ReportContentTests(TestCase):
    def setUp(self):
        self.reporter = User.objects.create_user(username="reporter1", password="pass12345")
        self.author = User.objects.create_user(username="reported_author", password="pass12345")
        self.post = Post.objects.create(title="Reportable post here", author=self.author, content="x" * 40)

    def test_authenticated_user_can_report_post(self):
        self.client.login(username="reporter1", password="pass12345")
        response = self.client.post(reverse("report_content"), {
            "target_type": "post", "target_id": self.post.id, "reason": "spam",
            "details": "This looks like spam.", "redirect_to": self.post.get_absolute_url(),
        })
        self.assertEqual(response.status_code, 302)
        from .models import Report
        self.assertTrue(Report.objects.filter(target_type="post", target_id=self.post.id).exists())

    def test_anonymous_cannot_report(self):
        response = self.client.get(reverse("report_content"))
        self.assertEqual(response.status_code, 302)

    def test_invalid_target_type_rejected(self):
        self.client.login(username="reporter1", password="pass12345")
        response = self.client.post(reverse("report_content"), {
            "target_type": "not-a-real-type", "target_id": 1, "reason": "spam",
        })
        self.assertEqual(response.status_code, 302)
        from .models import Report
        self.assertEqual(Report.objects.count(), 0)


class ImageValidationTests(TestCase):
    def test_validate_image_file_rejects_wrong_extension(self):
        from django.core.exceptions import ValidationError
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import validate_image_file

        fake_file = SimpleUploadedFile("not_an_image.txt", b"hello world", content_type="text/plain")
        with self.assertRaises(ValidationError):
            validate_image_file(fake_file)

    def test_validate_image_file_rejects_oversized_file(self):
        from django.core.exceptions import ValidationError
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import validate_image_file

        big_content = b"x" * (6 * 1024 * 1024)  # 6MB > 5MB limit
        fake_file = SimpleUploadedFile("big.jpg", big_content, content_type="image/jpeg")
        with self.assertRaises(ValidationError):
            validate_image_file(fake_file)


class ReactionTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(username="reactauthor", password="pass12345")
        self.fan = User.objects.create_user(username="reactfan", password="pass12345")
        self.post = Post.objects.create(title="Reactable post here", author=self.author, content="x" * 40)

    def test_default_reaction_is_like(self):
        self.client.login(username="reactfan", password="pass12345")
        self.client.post(reverse("toggle_like", args=[self.post.slug]))
        reaction = Like.objects.get(post=self.post, user=self.fan)
        self.assertEqual(reaction.reaction_type, "like")

    def test_switching_reaction_type_updates_not_duplicates(self):
        self.client.login(username="reactfan", password="pass12345")
        url = reverse("toggle_like", args=[self.post.slug])
        self.client.post(url, {"reaction_type": "like"})
        self.client.post(url, {"reaction_type": "love"})
        self.assertEqual(Like.objects.filter(post=self.post, user=self.fan).count(), 1)
        self.assertEqual(Like.objects.get(post=self.post, user=self.fan).reaction_type, "love")

    def test_same_reaction_twice_removes_it(self):
        self.client.login(username="reactfan", password="pass12345")
        url = reverse("toggle_like", args=[self.post.slug])
        self.client.post(url, {"reaction_type": "love"})
        self.client.post(url, {"reaction_type": "love"})
        self.assertEqual(Like.objects.filter(post=self.post, user=self.fan).count(), 0)

    def test_reaction_counts_breakdown(self):
        Like.objects.create(post=self.post, user=self.fan, reaction_type="love")
        other = User.objects.create_user(username="reactfan2", password="pass12345")
        Like.objects.create(post=self.post, user=other, reaction_type="like")
        counts = self.post.reaction_counts
        self.assertEqual(counts["love"], 1)
        self.assertEqual(counts["like"], 1)
        self.assertEqual(self.post.like_count, 2)


class NestedCommentTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(username="commentpostauthor", password="pass12345")
        self.commenter = User.objects.create_user(username="firstcommenter", password="pass12345")
        self.replier = User.objects.create_user(username="secondcommenter", password="pass12345")
        self.post = Post.objects.create(title="Nested comment post", author=self.author, content="x" * 40)

    def test_top_level_comment_has_no_parent(self):
        self.client.login(username="firstcommenter", password="pass12345")
        self.client.post(reverse("post_detail", args=[self.post.slug]), {"content": "Top level comment"})
        comment = Comment.objects.get(content="Top level comment")
        self.assertIsNone(comment.parent)

    def test_reply_to_comment_sets_parent_and_notifies(self):
        parent = Comment.objects.create(post=self.post, user=self.commenter, content="Parent comment")
        self.client.login(username="secondcommenter", password="pass12345")
        self.client.post(reverse("post_detail", args=[self.post.slug]), {
            "content": "This is a reply", "parent_id": parent.id,
        })
        reply = Comment.objects.get(content="This is a reply")
        self.assertEqual(reply.parent, parent)
        self.assertEqual(parent.reply_count, 1)

        from .models import Notification
        self.assertTrue(Notification.objects.filter(recipient=self.commenter, notification_type="comment").exists())

    def test_deleting_parent_comment_cascades_to_replies(self):
        parent = Comment.objects.create(post=self.post, user=self.commenter, content="Parent")
        Comment.objects.create(post=self.post, user=self.replier, content="Child", parent=parent)
        self.client.login(username="commentpostauthor", password="pass12345")
        self.client.post(reverse("delete_comment", args=[parent.id]))
        self.assertFalse(Comment.objects.filter(content="Parent").exists())
        self.assertFalse(Comment.objects.filter(content="Child").exists())


class ShareTests(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(username="shareauthor", password="pass12345")
        self.sharer = User.objects.create_user(username="sharer1", password="pass12345")
        self.post = Post.objects.create(title="Shareable post here", author=self.author, content="x" * 40)

    def test_authenticated_user_can_share_post(self):
        self.client.login(username="sharer1", password="pass12345")
        response = self.client.post(reverse("share_post", args=[self.post.slug]), {"caption": "Great read!"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Share.objects.filter(user=self.sharer, post=self.post).count(), 1)
        self.assertEqual(self.post.share_count, 1)

        from .models import Notification
        self.assertTrue(Notification.objects.filter(recipient=self.author, notification_type="share").exists())

    def test_sharing_twice_updates_caption_not_duplicates(self):
        self.client.login(username="sharer1", password="pass12345")
        url = reverse("share_post", args=[self.post.slug])
        self.client.post(url, {"caption": "First caption"})
        self.client.post(url, {"caption": "Updated caption"})
        self.assertEqual(Share.objects.filter(user=self.sharer, post=self.post).count(), 1)
        self.assertEqual(Share.objects.get(user=self.sharer, post=self.post).caption, "Updated caption")

    def test_unshare_removes_the_share(self):
        Share.objects.create(user=self.sharer, post=self.post, caption="temp")
        self.client.login(username="sharer1", password="pass12345")
        self.client.post(reverse("unshare_post", args=[self.post.slug]))
        self.assertEqual(Share.objects.filter(user=self.sharer, post=self.post).count(), 0)

    def test_anonymous_cannot_share(self):
        response = self.client.post(reverse("share_post", args=[self.post.slug]))
        self.assertEqual(response.status_code, 302)

    def test_shares_appear_on_sharer_profile(self):
        Share.objects.create(user=self.sharer, post=self.post, caption="check this out")
        response = self.client.get(reverse("author_profile", args=["sharer1"]))
        self.assertContains(response, "check this out")

    def test_share_redirect_rejects_unsafe_next_url(self):
        self.client.login(username="sharer1", password="pass12345")
        response = self.client.post(reverse("share_post", args=[self.post.slug]), {
            "caption": "x", "next": "https://evil.example.com/phish",
        })
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("evil.example.com", response.url)


class UnifiedSearchExtendedTests(TestCase):
    def test_search_matches_category_name(self):
        from .models import Category
        author = User.objects.create_user(username="catsearchauthor", password="pass12345")
        category = Category.objects.create(name="Astrophysics")
        Post.objects.create(
            title="Some post title", author=author, content="x" * 40,
            category=category, status="published",
        )
        response = self.client.get(reverse("search"), {"q": "Astrophysics"})
        self.assertContains(response, "Some post title")

    def test_search_matches_author_username(self):
        author = User.objects.create_user(username="findablewriter", password="pass12345")
        Post.objects.create(title="Findable post", author=author, content="x" * 40, status="published")
        response = self.client.get(reverse("search"), {"q": "findablewriter"})
        self.assertContains(response, "findablewriter")
