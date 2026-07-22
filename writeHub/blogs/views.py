from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.http import JsonResponse

from .views_errors import forbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from datetime import timedelta

from django.urls import reverse

from .forms import CommentForm, ContactForm, LoginForm, PostForm, ProfileForm, RegisterForm, ReviewForm
from .models import Bookmark, Category, Comment, Follow, Like, Notification, Post, Profile, Review, Share, Tag
from .throttle import get_client_ip, is_rate_limited

PAGE_SIZE = 6


def _safe_next_url(request, fallback):
    from django.utils.http import url_has_allowed_host_and_scheme

    candidate = request.POST.get("next") or request.POST.get("redirect_to")
    if candidate and url_has_allowed_host_and_scheme(
        candidate, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return candidate
    return fallback


# Public pages

def home(request):
    published = Post.objects.filter(status="published").select_related("author", "category")
    featured_posts = published.annotate(num_likes=Count("likes")).order_by("-num_likes", "-created_at")[:3]
    recent_posts = published.order_by("-created_at")[:4]
    categories = Category.objects.annotate(post_count=Count("posts")).order_by("-post_count")[:8]

    trending_cutoff = timezone.now() - timedelta(days=7)
    trending_posts = (
        published.filter(created_at__gte=trending_cutoff)
        .annotate(num_likes=Count("likes", distinct=True), num_comments=Count("comments", distinct=True))
        .annotate(engagement_score=(F("num_likes") * 3) + (F("num_comments") * 2) + F("total_views"))
        .order_by("-engagement_score")[:4]
    )

    return render(request, "home.html", {
        "featured_posts": featured_posts,
        "recent_posts": recent_posts,
        "categories": categories,
        "trending_posts": trending_posts,
    })


def post_list(request):
    posts = Post.objects.filter(status="published").select_related("author", "category").prefetch_related("tags")

    query = request.GET.get("q", "").strip()
    if query:
        posts = posts.filter(
            Q(title__icontains=query)
            | Q(content__icontains=query)
            | Q(author__username__icontains=query)
            | Q(author__first_name__icontains=query)
            | Q(author__last_name__icontains=query)
            | Q(category__name__icontains=query)
            | Q(tags__name__icontains=query)
        ).distinct()

    category_slug = request.GET.get("category", "").strip()
    active_category = None
    if category_slug:
        active_category = Category.objects.filter(slug=category_slug).first()
        if active_category:
            posts = posts.filter(category=active_category)

    tag_slug = request.GET.get("tag", "").strip()
    active_tag = None
    if tag_slug:
        active_tag = Tag.objects.filter(slug=tag_slug).first()
        if active_tag:
            posts = posts.filter(tags=active_tag)

    feed = request.GET.get("feed", "").strip()
    if feed == "following" and request.user.is_authenticated:
        followed_ids = Follow.objects.filter(follower=request.user).values_list("following_id", flat=True)
        posts = posts.filter(author_id__in=followed_ids)

    paginator = Paginator(posts, PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get("page"))

    categories = Category.objects.annotate(post_count=Count("posts")).order_by("name")
    popular_tags = Tag.objects.annotate(num_posts=Count("posts")).filter(num_posts__gt=0).order_by("-num_posts")[:15]

    return render(request, "blog/post_list.html", {
        "page_obj": page_obj,
        "posts": page_obj.object_list,
        "categories": categories,
        "popular_tags": popular_tags,
        "query": query,
        "active_category": active_category,
        "active_tag": active_tag,
        "active_feed": feed,
    })


def post_detail(request, slug):
    post = get_object_or_404(Post.objects.select_related("author", "author__profile", "category"), slug=slug)

    if post.status != "published" and post.author != request.user:
        return forbidden(request, "This post is not available.")

    # Deduplicate views per session
    viewed_key = f"viewed_post_{post.pk}"
    if not request.session.get(viewed_key):
        Post.objects.filter(pk=post.pk).update(total_views=post.total_views + 1)
        post.total_views += 1
        request.session[viewed_key] = True

    comments = post.comments.filter(parent__isnull=True).select_related("user", "user__profile").prefetch_related(
        "replies__user", "replies__user__profile"
    )
    comment_form = CommentForm()
    user_reaction = None
    if request.user.is_authenticated:
        existing_reaction = post.likes.filter(user=request.user).first()
        user_reaction = existing_reaction.reaction_type if existing_reaction else None

    if request.method == "POST":
        if not request.user.is_authenticated:
            messages.error(request, "Please log in to comment.")
            return redirect("login")

        if is_rate_limited(f"comment:{request.user.id}", limit=10, window_seconds=300):
            messages.error(request, "You're commenting too quickly. Please slow down a little.")
            return redirect("post_detail", slug=post.slug)

        comment_form = CommentForm(request.POST)
        if comment_form.is_valid():
            comment = comment_form.save(commit=False)
            comment.post = post
            comment.user = request.user

            parent_id = comment_form.cleaned_data.get("parent_id")
            parent_comment = None
            if parent_id:
                parent_comment = Comment.objects.filter(pk=parent_id, post=post).first()
                comment.parent = parent_comment

            comment.save()

            # Notify @mentioned users (but skip the post author and parent-comment
            # author if they're already going to receive the standard notification
            # below, to avoid double-pinging).
            from .templatetags.blog_extras import get_mentioned_usernames
            mentioned = get_mentioned_usernames(comment.content)
            if mentioned:
                skip = {request.user.username, post.author.username}
                if parent_comment:
                    skip.add(parent_comment.user.username)
                mention_users = User.objects.filter(username__in=mentioned).exclude(username__in=skip)
                for u in mention_users:
                    Notification.notify(
                        recipient=u,
                        actor=request.user,
                        notification_type="comment",
                        text=f"{request.user.username} mentioned you in a comment on \"{post.title}\".",
                        url=post.get_absolute_url(),
                    )

            notify_target = parent_comment.user if parent_comment else post.author
            if parent_comment:
                Notification.notify(
                    recipient=notify_target,
                    actor=request.user,
                    notification_type="comment",
                    text=f"{request.user.username} replied to your comment on \"{post.title}\".",
                    url=post.get_absolute_url(),
                )
            else:
                Notification.notify(
                    recipient=post.author,
                    actor=request.user,
                    notification_type="comment",
                    text=f"{request.user.username} commented on your post \"{post.title}\".",
                    url=post.get_absolute_url(),
                )
            messages.success(request, "Comment posted!")
            return redirect("post_detail", slug=post.slug)

    related_posts = Post.objects.filter(status="published", category=post.category).exclude(pk=post.pk)[:3]

    user_has_bookmarked = (
        request.user.is_authenticated and Bookmark.objects.filter(user=request.user, post=post).exists()
    )

    user_has_shared = False
    user_share_caption = ""
    if request.user.is_authenticated:
        existing_share = Share.objects.filter(user=request.user, post=post).first()
        if existing_share:
            user_has_shared = True
            user_share_caption = existing_share.caption

    reviews = post.reviews.select_related("user", "user__profile").exclude(user=post.author)
    user_review = None
    if request.user.is_authenticated:
        user_review = post.reviews.filter(user=request.user).first()
    review_form = ReviewForm(instance=user_review)

    return render(request, "blog/post_detail.html", {
        "post": post,
        "comments": comments,
        "comment_form": comment_form,
        "user_reaction": user_reaction,
        "user_has_bookmarked": user_has_bookmarked,
        "user_has_shared": user_has_shared,
        "user_share_caption": user_share_caption,
        "related_posts": related_posts,
        "reviews": reviews,
        "user_review": user_review,
        "review_form": review_form,
    })


@login_required
@require_POST
def submit_review(request, slug):
    post = get_object_or_404(Post, slug=slug)

    if post.author == request.user:
        messages.error(request, "You can't review your own post.")
        return redirect("post_detail", slug=post.slug)

    if is_rate_limited(f"review:{request.user.id}", limit=20, window_seconds=3600):
        messages.error(request, "You're submitting reviews too quickly. Please slow down.")
        return redirect("post_detail", slug=post.slug)

    existing = Review.objects.filter(post=post, user=request.user).first()
    form = ReviewForm(request.POST, instance=existing)
    if form.is_valid():
        review = form.save(commit=False)
        review.post = post
        review.user = request.user
        review.save()
        if not existing:
            Notification.notify(
                recipient=post.author,
                actor=request.user,
                notification_type="review",
                text=f"{request.user.username} left a {review.rating}-star review on \"{post.title}\".",
                url=post.get_absolute_url(),
            )
        messages.success(request, "Thanks for your review!")
    else:
        messages.error(request, "Please choose a star rating between 1 and 5.")

    return redirect(post.get_absolute_url() + "#reviews")


@login_required
@require_POST
def delete_review(request, review_id):
    review = get_object_or_404(Review, pk=review_id)
    if review.user != request.user and review.post.author != request.user and not request.user.is_staff:
        return forbidden(request, "You are not allowed to delete this review.")
    slug = review.post.slug
    review.delete()
    messages.success(request, "Review removed.")
    return redirect(reverse("post_detail", kwargs={"slug": slug}) + "#reviews")


def about(request):
    return render(request, "about.html")


def contact(request):
    if request.method == "POST":
        if is_rate_limited(f"contact:{get_client_ip(request)}", limit=5, window_seconds=3600):
            messages.error(request, "Too many messages sent. Please try again later.")
            return render(request, "contact.html", {"form": ContactForm()})

        form = ContactForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Thanks for reaching out! We'll get back to you soon.")
            return redirect("contact")
    else:
        form = ContactForm()
    return render(request, "contact.html", {"form": form})


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

def register(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        if is_rate_limited(f"register:{get_client_ip(request)}", limit=5, window_seconds=3600):
            messages.error(request, "Too many registration attempts from this location. Please try again later.")
            return render(request, "auth/register.html", {"form": RegisterForm()})

        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            auth_login(request, user)
            messages.success(request, f"Welcome to WriteHub, {user.username}!")
            return redirect("home")
    else:
        form = RegisterForm()

    return render(request, "auth/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = LoginForm(request.POST)
        client_ip = get_client_ip(request)
        if is_rate_limited(f"login:{client_ip}", limit=10, window_seconds=300):
            messages.error(request, "Too many login attempts. Please try again in a few minutes.")
            return render(request, "auth/login.html", {"form": form})

        if form.is_valid():
            username = form.cleaned_data["username"]
            password = form.cleaned_data["password"]
            user = authenticate(request, username=username, password=password)
            if user is not None:
                auth_login(request, user)
                if form.cleaned_data.get("remember_me"):
                    request.session.set_expiry(60 * 60 * 24 * 30)  # 30 days
                else:
                    request.session.set_expiry(0)  # expires when browser closes
                messages.success(request, f"Welcome back, {user.username}!")
                next_url = request.GET.get("next") or "home"
                return redirect(next_url)
            messages.error(request, "Invalid username or password.")
    else:
        form = LoginForm()

    return render(request, "auth/login.html", {"form": form})


@login_required
def logout_view(request):
    auth_logout(request)
    messages.success(request, "You have been logged out.")
    return redirect("home")


# ---------------------------------------------------------------------------
# Profile & Dashboard
# ---------------------------------------------------------------------------

@login_required
def user_profile(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)

    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES, instance=profile, user=request.user)
        if form.is_valid():
            form.save()
            request.user.first_name = form.cleaned_data.get("first_name", "")
            request.user.last_name = form.cleaned_data.get("last_name", "")
            request.user.save()
            messages.success(request, "Profile updated successfully!")
            return redirect("user_profile")
    else:
        form = ProfileForm(instance=profile, user=request.user)

    my_posts = Post.objects.filter(author=request.user).order_by("-created_at")
    my_shares = Share.objects.filter(user=request.user).select_related("post", "post__author").order_by("-created_at")

    return render(request, "auth/user_profile.html", {
        "profile": profile,
        "form": form,
        "my_posts": my_posts,
        "my_shares": my_shares,
    })


def author_profile(request, username):
    author = get_object_or_404(User, username=username)
    posts = Post.objects.filter(author=author, status="published").order_by("-created_at")
    shares = Share.objects.filter(user=author).select_related("post", "post__author").order_by("-created_at")
    is_following = (
        request.user.is_authenticated
        and Follow.objects.filter(follower=request.user, following=author).exists()
    )
    return render(request, "auth/profile.html", {
        "author": author,
        "posts": posts,
        "shares": shares,
        "is_following": is_following,
        "follower_count": author.followers.count(),
        "following_count": author.following.count(),
    })


@login_required
@require_POST
def toggle_follow(request, username):
    author = get_object_or_404(User, username=username)
    if author == request.user:
        messages.error(request, "You can't follow yourself.")
        return redirect("author_profile", username=username)

    follow, created = Follow.objects.get_or_create(follower=request.user, following=author)
    if not created:
        follow.delete()
        messages.success(request, f"Unfollowed {author.username}.")
    else:
        messages.success(request, f"You are now following {author.username}.")
        Notification.notify(
            recipient=author,
            actor=request.user,
            notification_type="follow",
            text=f"{request.user.username} started following you.",
            url=f"/author/{request.user.username}/",
        )
    return redirect("author_profile", username=username)


@login_required
@require_POST
def share_post(request, slug):
    from .forms import ShareForm

    post = get_object_or_404(Post, slug=slug)
    next_url = _safe_next_url(request, post.get_absolute_url())

    if is_rate_limited(f"share:{request.user.id}", limit=20, window_seconds=3600):
        messages.error(request, "You're sharing too quickly. Please try again later.")
        return redirect(next_url)

    form = ShareForm(request.POST)
    caption = form.cleaned_data.get("caption", "") if form.is_valid() else ""

    share, created = Share.objects.get_or_create(
        user=request.user, post=post, defaults={"caption": caption}
    )
    if not created:
        share.caption = caption
        share.save(update_fields=["caption"])
        messages.success(request, "Share updated on your profile.")
    else:
        messages.success(request, "Shared to your profile!")
        Notification.notify(
            recipient=post.author,
            actor=request.user,
            notification_type="share",
            text=f"{request.user.username} shared your post \"{post.title}\".",
            url=post.get_absolute_url(),
        )

    return redirect(next_url)


@login_required
@require_POST
def unshare_post(request, slug):
    post = get_object_or_404(Post, slug=slug)
    next_url = _safe_next_url(request, post.get_absolute_url())
    Share.objects.filter(user=request.user, post=post).delete()
    messages.success(request, "Removed from your shared posts.")
    return redirect(next_url)


@login_required
@require_POST
def toggle_bookmark(request, slug):
    post = get_object_or_404(Post, slug=slug)
    bookmark, created = Bookmark.objects.get_or_create(user=request.user, post=post)
    if not created:
        bookmark.delete()
        messages.success(request, "Removed from your bookmarks.")
    else:
        messages.success(request, "Saved to your bookmarks.")
    return redirect("post_detail", slug=slug)


@login_required
def my_bookmarks(request):
    bookmarks = Bookmark.objects.filter(user=request.user).select_related("post", "post__author")
    return render(request, "blog/bookmarks.html", {"bookmarks": bookmarks})


@login_required
def notifications_list(request):
    notifications = Notification.objects.filter(recipient=request.user).select_related("actor")
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    return render(request, "notifications/list.html", {"notifications": notifications})


@login_required
@require_POST
def report_content(request):
    from .forms import ReportForm
    from .models import Report

    target_type = request.POST.get("target_type")
    target_id = request.POST.get("target_id")
    redirect_to = _safe_next_url(request, "home")

    valid_types = dict(Report.TARGET_CHOICES)
    if target_type not in valid_types or not target_id:
        messages.error(request, "Invalid report target.")
        return redirect(redirect_to)

    if is_rate_limited(f"report:{request.user.id}", limit=20, window_seconds=3600):
        messages.error(request, "You've submitted too many reports. Please try again later.")
        return redirect(redirect_to)

    form = ReportForm(request.POST)
    if form.is_valid():
        Report.objects.create(
            reporter=request.user,
            target_type=target_type,
            target_id=target_id,
            reason=form.cleaned_data["reason"],
            details=form.cleaned_data["details"],
        )
        messages.success(request, "Thanks for the report — our team will review it.")
    else:
        messages.error(request, "Please choose a reason for the report.")

    return redirect(redirect_to)


def search(request):
    query = request.GET.get("q", "").strip()
    post_results, topic_results, author_results = [], [], []

    if query:
        post_results = Post.objects.filter(status="published").filter(
            Q(title__icontains=query)
            | Q(content__icontains=query)
            | Q(author__username__icontains=query)
            | Q(author__first_name__icontains=query)
            | Q(author__last_name__icontains=query)
            | Q(category__name__icontains=query)
            | Q(tags__name__icontains=query)
        ).select_related("author", "category").distinct()[:12]

        try:
            from forum.models import Topic
            topic_results = Topic.objects.filter(
                Q(title__icontains=query) | Q(body__icontains=query) | Q(category__name__icontains=query)
            ).select_related("author", "category").distinct()[:10]
        except Exception:
            topic_results = []

        author_results = User.objects.filter(
            Q(username__icontains=query) | Q(first_name__icontains=query) | Q(last_name__icontains=query)
        ).select_related("profile").distinct()[:8]

    return render(request, "blog/search_results.html", {
        "query": query,
        "post_results": post_results,
        "topic_results": topic_results,
        "author_results": author_results,
    })


@login_required
def dashboard(request):
    my_posts = Post.objects.filter(author=request.user).annotate(
        num_likes=Count("likes", distinct=True), num_comments=Count("comments", distinct=True)
    ).order_by("-created_at")

    total_blogs = my_posts.count()
    total_views = sum(p.total_views for p in my_posts)
    total_likes = sum(p.num_likes for p in my_posts)
    total_comments = sum(p.num_comments for p in my_posts)

    recent_comments = Comment.objects.filter(post__author=request.user).exclude(
        user=request.user
    ).select_related("user", "post").order_by("-created_at")[:5]

    # Engagement over the last 30 days: counts of likes and comments per day
    # on this author's posts. We produce a dense day list (fills zeros) so
    # the front-end chart isn't full of gaps.
    from django.db.models.functions import TruncDate
    since = timezone.now().date() - timedelta(days=29)
    my_post_ids = list(my_posts.values_list("pk", flat=True))

    likes_by_day = dict(
        Like.objects.filter(post_id__in=my_post_ids, created_at__date__gte=since)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(n=Count("id"))
        .values_list("day", "n")
    )
    comments_by_day = dict(
        Comment.objects.filter(post_id__in=my_post_ids, created_at__date__gte=since)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(n=Count("id"))
        .values_list("day", "n")
    )

    labels, likes_series, comments_series = [], [], []
    for i in range(30):
        day = since + timedelta(days=i)
        labels.append(day.strftime("%b %d"))
        likes_series.append(likes_by_day.get(day, 0))
        comments_series.append(comments_by_day.get(day, 0))

    # Top-performing posts by simple engagement score.
    top_posts = sorted(
        my_posts, key=lambda p: (p.num_likes * 3 + p.num_comments * 2 + p.total_views), reverse=True
    )[:5]

    return render(request, "blogger/dashboard.html", {
        "blogs": my_posts,
        "total_blogs": total_blogs,
        "total_views": total_views,
        "total_likes": total_likes,
        "total_comments": total_comments,
        "recent_comments": recent_comments,
        "chart_labels": labels,
        "chart_likes": likes_series,
        "chart_comments": comments_series,
        "top_posts": top_posts,
    })


# Post CRUD

@login_required
def post_create(request):
    if request.method == "POST":
        form = PostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = request.user
            post.save()
            form.save_tags(post)
            messages.success(request, "Your post has been published!")
            return redirect("post_detail", slug=post.slug)
    else:
        form = PostForm()

    return render(request, "blog/post_form.html", {"form": form, "is_edit": False})


@login_required
def post_edit(request, slug):
    post = get_object_or_404(Post, slug=slug)
    if post.author != request.user and not request.user.is_staff:
        return forbidden(request, "You are not allowed to edit this post.")

    if request.method == "POST":
        form = PostForm(request.POST, request.FILES, instance=post)
        if form.is_valid():
            form.save()
            form.save_tags(post)
            messages.success(request, "Post updated successfully!")
            return redirect("post_detail", slug=post.slug)
    else:
        form = PostForm(instance=post)

    return render(request, "blog/post_form.html", {"form": form, "is_edit": True, "post": post})


@login_required
def post_delete(request, slug):
    post = get_object_or_404(Post, slug=slug)
    if post.author != request.user and not request.user.is_staff:
        return forbidden(request, "You are not allowed to delete this post.")

    if request.method == "POST":
        post.delete()
        messages.success(request, "Post deleted.")
        return redirect("dashboard")

    return render(request, "blog/post_confirm_delete.html", {"post": post})


@login_required
@require_POST
def toggle_like(request, slug):
    post = get_object_or_404(Post, slug=slug)
    reaction_type = request.POST.get("reaction_type", "like")
    if reaction_type not in dict(Like.REACTION_CHOICES):
        reaction_type = "like"

    existing = Like.objects.filter(post=post, user=request.user).first()
    if existing and existing.reaction_type == reaction_type:
        existing.delete()
        user_reaction = None
    elif existing:
        existing.reaction_type = reaction_type
        existing.save(update_fields=["reaction_type"])
        user_reaction = reaction_type
    else:
        Like.objects.create(post=post, user=request.user, reaction_type=reaction_type)
        user_reaction = reaction_type
        Notification.notify(
            recipient=post.author,
            actor=request.user,
            notification_type="like",
            text=f"{request.user.username} reacted to your post \"{post.title}\".",
            url=post.get_absolute_url(),
        )

    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({
            "user_reaction": user_reaction,
            "like_count": post.like_count,
            "reaction_counts": post.reaction_counts,
        })

    return redirect("post_detail", slug=post.slug)


@login_required
@require_POST
def delete_comment(request, comment_id):
    comment = get_object_or_404(Comment, pk=comment_id)
    if comment.user != request.user and comment.post.author != request.user and not request.user.is_staff:
        return forbidden(request, "You are not allowed to delete this comment.")
    slug = comment.post.slug
    comment.delete()
    messages.success(request, "Comment removed.")
    return redirect("post_detail", slug=slug)


@require_POST
def subscribe_newsletter(request):
    from django.core.validators import validate_email
    from django.core.exceptions import ValidationError
    from .models import Subscriber

    email = (request.POST.get("email") or "").strip().lower()
    next_url = _safe_next_url(request, "/")

    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, "Please enter a valid email address.")
        return redirect(next_url)

    if is_rate_limited(f"subscribe:{get_client_ip(request)}", limit=5, window_seconds=3600):
        messages.error(request, "Too many subscription attempts from this IP. Try again later.")
        return redirect(next_url)

    sub, created = Subscriber.objects.get_or_create(email=email)
    if not created and not sub.is_active:
        sub.is_active = True
        sub.unsubscribed_at = None
        sub.save(update_fields=["is_active", "unsubscribed_at"])
        messages.success(request, "Welcome back! You're subscribed again.")
    elif created:
        messages.success(request, "Thanks for subscribing! You'll hear from us soon.")
    else:
        messages.info(request, "You're already subscribed.")
    return redirect(next_url)
