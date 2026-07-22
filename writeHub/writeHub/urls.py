from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path
from django.views.generic import TemplateView

from blogs.feeds import LatestPostsFeed
from blogs.sitemaps import PostSitemap, StaticViewSitemap, TopicSitemap

sitemaps = {
    "posts": PostSitemap,
    "static": StaticViewSitemap,
    "forum_topics": TopicSitemap,
}

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("blogs.urls")),
    path("forum/", include("forum.urls")),
    path("messages/", include("messaging.urls")),

    # Password reset (built-in Django auth views, custom templates)
    path(
        "password-reset/",
        auth_views.PasswordResetView.as_view(
            template_name="auth/password_reset.html",
            email_template_name="auth/password_reset_email.html",
            subject_template_name="auth/password_reset_subject.txt",
            success_url="/password-reset/done/",
        ),
        name="password_reset",
    ),
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(template_name="auth/password_reset_done.html"),
        name="password_reset_done",
    ),
    path(
        "reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="auth/password_reset_confirm.html",
            success_url="/reset/done/",
        ),
        name="password_reset_confirm",
    ),
    path(
        "reset/done/",
        auth_views.PasswordResetCompleteView.as_view(template_name="auth/password_reset_complete.html"),
        name="password_reset_complete",
    ),
    path(
        "profile/password/",
        auth_views.PasswordChangeView.as_view(
            template_name="auth/password_change.html",
            success_url="/profile/password/done/",
        ),
        name="password_change",
    ),
    path(
        "profile/password/done/",
        auth_views.PasswordChangeDoneView.as_view(template_name="auth/password_change_done.html"),
        name="password_change_done",
    ),

    # SEO
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("feed/", LatestPostsFeed(), name="post_feed"),
    path("robots.txt", TemplateView.as_view(template_name="robots.txt", content_type="text/plain"), name="robots"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.BASE_DIR / "public" / "static")

handler400 = "blogs.views_errors.error_400"
handler403 = "blogs.views_errors.error_403"
handler404 = "blogs.views_errors.error_404"
handler500 = "blogs.views_errors.error_500"
