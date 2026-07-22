from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.db.models.signals import post_save
from django.dispatch import receiver


def validate_image_file(image):
    max_size_mb = 5
    if image.size > max_size_mb * 1024 * 1024:
        raise ValidationError(f"Image file too large. Maximum size is {max_size_mb}MB.")

    valid_extensions = [".jpg", ".jpeg", ".png", ".gif", ".webp"]
    ext = "." + image.name.rsplit(".", 1)[-1].lower() if "." in image.name else ""
    if ext not in valid_extensions:
        raise ValidationError("Unsupported file type. Please upload a JPG, PNG, GIF, or WEBP image.")


class Profile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    bio = models.TextField(blank=True, max_length=500)
    avatar = models.ImageField(upload_to="profile_pics/", blank=True, null=True, validators=[validate_image_file])
    profession = models.CharField(max_length=100, blank=True)
    website = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.user.username

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        resize_image_field(self.avatar, max_dimensions=(500, 500))

    @property
    def avatar_url(self):
        if self.avatar and hasattr(self.avatar, "url"):
            return self.avatar.url
        return "/static/default-avatar.png"


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_or_update_profile(sender, instance, created, **kwargs):
    Profile.objects.get_or_create(user=instance)


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=100, unique=True, blank=True)

    class Meta:
        verbose_name_plural = "Categories"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=60, unique=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    @staticmethod
    def parse_tag_string(raw):
        if not raw:
            return []
        seen = []
        for chunk in raw.split(","):
            name = chunk.strip()
            if name and name.lower() not in [s.lower() for s in seen]:
                seen.append(name[:50])
        return seen[:10]  # cap to avoid abuse


class Post(models.Model):
    STATUS_CHOICES = (
        ("draft", "Draft"),
        ("published", "Published"),
    )

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="posts"
    )
    category = models.ForeignKey(
        Category, on_delete=models.SET_NULL, null=True, blank=True, related_name="posts"
    )
    tags = models.ManyToManyField(Tag, blank=True, related_name="posts")
    content = models.TextField()
    excerpt = models.CharField(max_length=300, blank=True)
    thumbnail = models.ImageField(upload_to="blog_images/", blank=True, null=True, validators=[validate_image_file])
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="published")
    total_views = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["-created_at"]),
            models.Index(fields=["slug"]),
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title)[:200] or "post"
            slug = base_slug
            counter = 1
            while Post.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                counter += 1
                slug = f"{base_slug}-{counter}"
            self.slug = slug
        if not self.excerpt:
            self.excerpt = (self.content[:270] + "...") if len(self.content) > 270 else self.content
        super().save(*args, **kwargs)
        resize_image_field(self.thumbnail, max_dimensions=(1200, 800))

    def get_absolute_url(self):
        return reverse("post_detail", kwargs={"slug": self.slug})

    @property
    def thumbnail_url(self):
        if self.thumbnail and hasattr(self.thumbnail, "url"):
            return self.thumbnail.url
        return "https://images.unsplash.com/photo-1499750310107-5fef28a66643?q=80&w=1200&auto=format&fit=crop"

    @property
    def like_count(self):
        return self.likes.count()

    @property
    def love_count(self):
        return self.likes.filter(reaction_type="love").count()

    @property
    def reaction_counts(self):
        return {
            "like": self.likes.filter(reaction_type="like").count(),
            "love": self.likes.filter(reaction_type="love").count(),
        }

    @property
    def comment_count(self):
        return self.comments.count()

    @property
    def share_count(self):
        return self.shares.count()

    @property
    def review_count(self):
        return self.reviews.count()

    @property
    def average_rating(self):
        agg = self.reviews.aggregate(avg=models.Avg("rating"))
        return round(agg["avg"], 1) if agg["avg"] else 0

    @property
    def rating_breakdown(self):
        counts = {star: 0 for star in range(5, 0, -1)}
        for row in self.reviews.values("rating").annotate(total=models.Count("id")):
            counts[row["rating"]] = row["total"]
        return counts

    def reading_time(self):
        words = len(self.content.split())
        return max(1, round(words / 200))


class Comment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments")
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="replies"
    )
    content = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Comment by {self.user.username} on {self.post.title}"

    @property
    def reply_count(self):
        return self.replies.count()


class Like(models.Model):
    REACTION_CHOICES = (
        ("like", "👍 Like"),
        ("love", "❤️ Love"),
    )
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="likes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="likes")
    reaction_type = models.CharField(max_length=10, choices=REACTION_CHOICES, default="like")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("post", "user")

    def __str__(self):
        return f"{self.user.username} {self.reaction_type}s {self.post.title}"

    @property
    def emoji(self):
        return "❤️" if self.reaction_type == "love" else "👍"


def resize_image_field(image_field, max_dimensions=(1200, 1200)):
    if not image_field:
        return
    try:
        from PIL import Image
        img = Image.open(image_field.path)
        if img.width <= max_dimensions[0] and img.height <= max_dimensions[1]:
            return
        img.thumbnail(max_dimensions)
        if img.mode in ("RGBA", "P") and image_field.path.lower().endswith((".jpg", ".jpeg")):
            img = img.convert("RGB")
        img.save(image_field.path, quality=85, optimize=True)
    except Exception:
        # Never let a thumbnailing failure block the upload -- the original image is still fine.
        pass
class Review(models.Model):

    RATING_CHOICES = [(i, f"{i} Star{'s' if i != 1 else ''}") for i in range(1, 6)]

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="reviews")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(choices=RATING_CHOICES)
    body = models.TextField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("post", "user")  # one review per reader per post (editable afterwards)
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} rated {self.post.title} {self.rating}/5"


class Share(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="shares")
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="shares")
    caption = models.CharField(max_length=280, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "post")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} shared {self.post.title}"


class Follow(models.Model):
    follower = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="following")
    following = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="followers")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("follower", "following")

    def __str__(self):
        return f"{self.follower.username} follows {self.following.username}"


class Bookmark(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookmarks")
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="bookmarked_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "post")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} bookmarked {self.post.title}"


class Notification(models.Model):

    TYPE_CHOICES = (
        ("comment", "New comment"),
        ("like", "New like"),
        ("follow", "New follower"),
        ("forum_reply", "New forum reply"),
        ("message", "New message"),
        ("share", "Post shared"),
        ("review", "New review"),
    )

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+", null=True, blank=True
    )
    notification_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    text = models.CharField(max_length=255)
    url = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.notification_type} -> {self.recipient.username}"

    @classmethod
    def notify(cls, recipient, actor, notification_type, text, url=""):
        if recipient == actor:
            return None  # don't notify users about their own actions
        return cls.objects.create(
            recipient=recipient, actor=actor, notification_type=notification_type, text=text, url=url
        )


class Report(models.Model):

    TARGET_CHOICES = (
        ("post", "Blog Post"),
        ("comment", "Comment"),
        ("topic", "Forum Topic"),
        ("reply", "Forum Reply"),
        ("user", "User"),
    )
    REASON_CHOICES = (
        ("spam", "Spam or advertising"),
        ("harassment", "Harassment or hate speech"),
        ("inappropriate", "Inappropriate content"),
        ("misinformation", "Misinformation"),
        ("other", "Other"),
    )

    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports_filed")
    target_type = models.CharField(max_length=10, choices=TARGET_CHOICES)
    target_id = models.PositiveIntegerField()
    target_repr = models.CharField(max_length=200, blank=True)
    reason = models.CharField(max_length=20, choices=REASON_CHOICES)
    details = models.TextField(max_length=1000, blank=True)
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_target_type_display()} #{self.target_id} reported by {self.reporter.username}"


class ContactMessage(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField()
    subject = models.CharField(max_length=200, blank=True)
    message = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} - {self.subject or 'No subject'}"


class Subscriber(models.Model):

    email = models.EmailField(unique=True)
    is_active = models.BooleanField(default=True)
    subscribed_at = models.DateTimeField(auto_now_add=True)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-subscribed_at"]

    def __str__(self):
        return self.email
