from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),

    # Auth
    path("register/", views.register, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),

    # Profile & dashboard
    path("profile/", views.user_profile, name="user_profile"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("author/<str:username>/", views.author_profile, name="author_profile"),
    path("author/<str:username>/follow/", views.toggle_follow, name="toggle_follow"),

    # Blog posts
    path("posts/", views.post_list, name="post_list"),
    path("posts/new/", views.post_create, name="post_create"),
    path("posts/<slug:slug>/", views.post_detail, name="post_detail"),
    path("posts/<slug:slug>/edit/", views.post_edit, name="post_edit"),
    path("posts/<slug:slug>/delete/", views.post_delete, name="post_delete"),
    path("posts/<slug:slug>/like/", views.toggle_like, name="toggle_like"),
    path("posts/<slug:slug>/bookmark/", views.toggle_bookmark, name="toggle_bookmark"),
    path("posts/<slug:slug>/share/", views.share_post, name="share_post"),
    path("posts/<slug:slug>/unshare/", views.unshare_post, name="unshare_post"),
    path("comments/<int:comment_id>/delete/", views.delete_comment, name="delete_comment"),
    path("posts/<slug:slug>/review/", views.submit_review, name="submit_review"),
    path("reviews/<int:review_id>/delete/", views.delete_review, name="delete_review"),

    # Bookmarks, search, notifications
    path("bookmarks/", views.my_bookmarks, name="my_bookmarks"),
    path("search/", views.search, name="search"),
    path("notifications/", views.notifications_list, name="notifications_list"),
    path("report/", views.report_content, name="report_content"),
    path("subscribe/", views.subscribe_newsletter, name="subscribe_newsletter"),
]
