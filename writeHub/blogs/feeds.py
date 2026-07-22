from django.contrib.syndication.views import Feed
from django.urls import reverse

from .models import Post


class LatestPostsFeed(Feed):
    title = "WriteHub - Latest Posts"
    link = "/feed/"
    description = "The latest published posts on WriteHub."

    def items(self):
        return Post.objects.filter(status="published").order_by("-created_at")[:20]

    def item_title(self, item):
        return item.title

    def item_description(self, item):
        return item.excerpt

    def item_link(self, item):
        return reverse("post_detail", args=[item.slug])

    def item_author_name(self, item):
        return item.author.username

    def item_pubdate(self, item):
        return item.created_at
