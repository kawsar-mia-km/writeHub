from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files import File
from django.core.management.base import BaseCommand

from blogs.models import Category, Post

CATEGORIES = [
    "Web Development", "Science", "Django", "DevOps", "Lifestyle", "AI & Machine Learning",
    "Technology", "Business & Finance", "Health & Wellness", "Travel", "Food & Cooking",
    "Education", "Sports", "Entertainment", "Personal Development", "Art & Design",
    "Photography", "Music", "Books & Literature", "Movies & TV", "Fashion & Beauty",
    "Parenting & Family", "Environment & Sustainability", "Gaming", "Startups & Entrepreneurship",
    "Politics & Current Affairs", "History", "Relationships", "Productivity", "Mental Health",
    "Cybersecurity", "Mobile Development", "Data Science", "Cloud Computing", "Open Source",
    "Career Advice", "Automobiles", "Real Estate", "Spirituality", "DIY & Crafts",
]

DEMO_POSTS = [
    {
        "title": "How to Master Tailwind CSS in 30 Days",
        "category": "Web Development",
        "content": (
            "Tailwind CSS has transformed the way developers style modern web applications. "
            "In this guide we walk through a practical 30-day plan to go from complete beginner "
            "to confidently building responsive, production-ready interfaces.\n\n"
            "Start by learning the utility-first mindset: instead of writing custom CSS classes, "
            "you compose small utility classes directly in your markup. This keeps styles close "
            "to the components that use them and makes refactoring far easier.\n\n"
            "Over the following weeks, practice building real layouts -- navbars, cards, forms, "
            "and dashboards -- while gradually exploring responsive design, dark mode, and custom "
            "themes. By the end of the month you will be able to prototype full pages in minutes."
        ),
    },
    {
        "title": "Understanding Django's ORM: A Complete Guide",
        "category": "Django",
        "content": (
            "Django's Object-Relational Mapper (ORM) lets you interact with your database using "
            "plain Python instead of writing raw SQL. This article walks through querysets, "
            "filtering, aggregation, and select_related/prefetch_related for performance.\n\n"
            "We also cover model relationships -- ForeignKey, OneToOneField, and ManyToManyField -- "
            "and how Django translates them into efficient SQL joins behind the scenes.\n\n"
            "Finally, we look at common pitfalls such as the N+1 query problem and how to avoid it "
            "using Django's built-in query optimization tools."
        ),
    },
    {
        "title": "The Future of Web Development",
        "category": "Web Development",
        "content": (
            "Web development keeps evolving at a rapid pace. From server components to edge "
            "computing, this article explores the emerging trends and technologies shaping how "
            "we build for the web in the years ahead.\n\n"
            "We discuss the rise of full-stack frameworks that blur the line between frontend and "
            "backend, the growing importance of accessibility and performance budgets, and how AI "
            "tools are changing developer workflows.\n\n"
            "Whether you're a beginner or a seasoned engineer, staying curious and adaptable "
            "remains the best strategy for long-term growth in this field."
        ),
    },
    {
        "title": "Curiosity Rover Finds Long-Chain Carbon Molecules on Mars",
        "category": "Science",
        "content": (
            "NASA's Curiosity rover has detected long-chain carbon molecules in a Martian rock "
            "sample, a discovery that adds another intriguing piece to the puzzle of whether Mars "
            "once hosted the building blocks of life.\n\n"
            "Scientists caution that carbon-based molecules alone are not proof of biological "
            "activity, since similar compounds can form through purely chemical processes. Still, "
            "the finding highlights how much we still have to learn about the red planet's past.\n\n"
            "Future missions, including sample-return efforts, aim to bring Martian material back "
            "to Earth for more detailed analysis in terrestrial laboratories."
        ),
    },
    {
        "title": "Optimizing Your Django Application for Performance",
        "category": "DevOps",
        "content": (
            "As your Django application grows, performance can start to suffer if you don't plan "
            "ahead. This post covers practical techniques: database indexing, query optimization, "
            "caching with Redis, and serving static files efficiently with WhiteNoise or a CDN.\n\n"
            "We also look at deployment best practices -- using Gunicorn behind Nginx, enabling "
            "gzip compression, and monitoring your application with proper logging.\n\n"
            "Small, incremental improvements across these areas compound into a noticeably faster "
            "and more reliable experience for your users."
        ),
    },
]


class Command(BaseCommand):
    help = "Seed the database with demo categories and blog posts (safe to run multiple times)."

    def handle(self, *args, **options):
        author, created = User.objects.get_or_create(
            username="writehub_demo",
            defaults={"email": "demo@writehub.local", "first_name": "WriteHub", "last_name": "Team"},
        )
        if created:
            author.set_password("DemoPass123!")
            author.save()
            self.stdout.write(self.style.SUCCESS("Created demo author 'writehub_demo' (password: DemoPass123!)"))

        category_map = {}
        for name in CATEGORIES:
            category, _ = Category.objects.get_or_create(name=name)
            category_map[name] = category

        try:
            from forum.models import ForumCategory
            forum_categories = [
                ("General Discussion", "Talk about anything related to writing and the platform."),
                ("Writing Help", "Get feedback and advice on your drafts."),
                ("Introductions", "New here? Say hello!"),
                ("Feedback & Suggestions", "Help us improve WriteHub."),
            ]
            for name, description in forum_categories:
                ForumCategory.objects.get_or_create(name=name, defaults={"description": description})
            self.stdout.write(self.style.SUCCESS("Forum categories seeded."))
        except Exception as exc:
            self.stdout.write(self.style.WARNING(f"Skipped forum seeding: {exc}"))

        sample_images_dir = Path(settings.BASE_DIR) / "public" / "static" / "blog_images"
        available_images = sorted(sample_images_dir.glob("*.jpg")) if sample_images_dir.exists() else []

        created_count = 0
        for i, data in enumerate(DEMO_POSTS):
            if Post.objects.filter(title=data["title"]).exists():
                continue
            post = Post(
                title=data["title"],
                author=author,
                category=category_map[data["category"]],
                content=data["content"],
                status="published",
            )
            if available_images:
                image_path = available_images[i % len(available_images)]
                with open(image_path, "rb") as f:
                    post.thumbnail.save(image_path.name, File(f), save=False)
            post.save()
            created_count += 1

        self.stdout.write(self.style.SUCCESS(f"Seed complete. {created_count} new post(s) created."))
