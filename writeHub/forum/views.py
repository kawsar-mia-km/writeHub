from django.contrib import messages as flash
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count
from blogs.views_errors import forbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import ReplyForm, TopicForm
from .models import ForumCategory, Reply, Topic

from blogs.throttle import is_rate_limited


def forum_home(request):
    categories = ForumCategory.objects.annotate(num_topics=Count("topics")).order_by("name")
    recent_topics = Topic.objects.select_related("author", "category").order_by("-updated_at")[:6]
    return render(request, "forum/forum_home.html", {
        "categories": categories,
        "recent_topics": recent_topics,
    })


def category_detail(request, slug):
    category = get_object_or_404(ForumCategory, slug=slug)
    topics = category.topics.select_related("author").annotate(num_replies=Count("replies"))

    paginator = Paginator(topics, 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(request, "forum/category_detail.html", {
        "category": category,
        "page_obj": page_obj,
        "topics": page_obj.object_list,
    })


def topic_detail(request, slug):
    topic = get_object_or_404(Topic.objects.select_related("author", "category"), slug=slug)

    viewed_key = f"viewed_topic_{topic.pk}"
    if not request.session.get(viewed_key):
        Topic.objects.filter(pk=topic.pk).update(total_views=topic.total_views + 1)
        topic.total_views += 1
        request.session[viewed_key] = True

    replies = topic.replies.select_related("author", "author__profile")

    if request.method == "POST":
        if not request.user.is_authenticated:
            flash.error(request, "Please log in to reply.")
            return redirect("login")
        if topic.is_locked:
            flash.error(request, "This topic is locked and no longer accepts replies.")
            return redirect("forum:topic_detail", slug=slug)

        if is_rate_limited(f"forum_reply:{request.user.id}", limit=15, window_seconds=300):
            flash.error(request, "You're replying too quickly. Please slow down a little.")
            return redirect("forum:topic_detail", slug=slug)

        form = ReplyForm(request.POST)
        if form.is_valid():
            reply = form.save(commit=False)
            reply.topic = topic
            reply.author = request.user
            reply.save()
            Topic.objects.filter(pk=topic.pk).update()  # touch updated_at via save below
            topic.save(update_fields=["updated_at"])

            if topic.author != request.user:
                from blogs.models import Notification
                Notification.notify(
                    recipient=topic.author,
                    actor=request.user,
                    notification_type="forum_reply",
                    text=f"{request.user.username} replied to your topic \"{topic.title}\".",
                    url=topic.get_absolute_url(),
                )
            flash.success(request, "Reply posted!")
            return redirect("forum:topic_detail", slug=slug)
    else:
        form = ReplyForm()

    return render(request, "forum/topic_detail.html", {
        "topic": topic,
        "replies": replies,
        "form": form,
    })


@login_required
def topic_create(request):
    if request.method == "POST":
        if is_rate_limited(f"topic_create:{request.user.id}", limit=10, window_seconds=3600):
            flash.error(request, "You're posting topics too quickly. Please try again later.")
            return render(request, "forum/topic_form.html", {"form": TopicForm()})

        form = TopicForm(request.POST)
        if form.is_valid():
            topic = form.save(commit=False)
            topic.author = request.user
            topic.save()
            flash.success(request, "Topic posted!")
            return redirect("forum:topic_detail", slug=topic.slug)
    else:
        form = TopicForm()

    return render(request, "forum/topic_form.html", {"form": form})


@login_required
@require_POST
def topic_delete(request, slug):
    topic = get_object_or_404(Topic, slug=slug)
    if topic.author != request.user and not request.user.is_staff:
        return forbidden(request, "You are not allowed to delete this topic.")
    topic.delete()
    flash.success(request, "Topic deleted.")
    return redirect("forum:forum_home")


@login_required
@require_POST
def reply_delete(request, reply_id):
    reply = get_object_or_404(Reply, pk=reply_id)
    if reply.author != request.user and reply.topic.author != request.user and not request.user.is_staff:
        return forbidden(request, "You are not allowed to delete this reply.")
    slug = reply.topic.slug
    reply.delete()
    flash.success(request, "Reply deleted.")
    return redirect("forum:topic_detail", slug=slug)
