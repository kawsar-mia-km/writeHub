from django.contrib import admin

from .models import ForumCategory, Reply, Topic


@admin.register(ForumCategory)
class ForumCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "topic_count")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "author", "is_pinned", "is_locked", "total_views", "created_at")
    list_filter = ("category", "is_pinned", "is_locked")
    search_fields = ("title", "body", "author__username")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(Reply)
class ReplyAdmin(admin.ModelAdmin):
    list_display = ("author", "topic", "created_at")
    search_fields = ("body", "author__username", "topic__title")
