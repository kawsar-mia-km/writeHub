from django.urls import path

from . import views

app_name = "forum"

urlpatterns = [
    path("", views.forum_home, name="forum_home"),
    path("new/", views.topic_create, name="topic_create"),
    path("category/<slug:slug>/", views.category_detail, name="category_detail"),
    path("topic/<slug:slug>/", views.topic_detail, name="topic_detail"),
    path("topic/<slug:slug>/delete/", views.topic_delete, name="topic_delete"),
    path("reply/<int:reply_id>/delete/", views.reply_delete, name="reply_delete"),
]
