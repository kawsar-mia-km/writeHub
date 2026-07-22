from django.db import migrations
from django.utils.text import slugify

NEW_CATEGORIES = [
    "Web Development", "Science", "Django", "DevOps", "Lifestyle", "AI & Machine Learning",
    "Technology", "Business & Finance", "Health & Wellness", "Travel", "Food & Cooking",
    "Education", "Sports", "Entertainment", "Personal Development", "Art & Design",
    "Photography", "Music", "Books & Literature", "Movies & TV", "Fashion & Beauty",
    "Parenting & Family", "Environment & Sustainability", "Gaming", "Startups & Entrepreneurship",
    "Politics & Current Affairs", "History", "Relationships", "Productivity", "Mental Health",
    "Cybersecurity", "Mobile Development", "Data Science", "Cloud Computing", "Open Source",
    "Career Advice", "Automobiles", "Real Estate", "Spirituality", "DIY & Crafts",
]


def add_categories(apps, schema_editor):
    Category = apps.get_model("blogs", "Category")
    for name in NEW_CATEGORIES:
        if not Category.objects.filter(name=name).exists():
            Category.objects.create(name=name, slug=slugify(name))


def remove_categories(apps, schema_editor):
    # No-op: rolling back shouldn't drop categories that may already have posts.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("blogs", "0005_alter_notification_notification_type_review"),
    ]

    operations = [
        migrations.RunPython(add_categories, remove_categories),
    ]
