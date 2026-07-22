# WriteHub

A blogging and community platform built with Django. Publish articles in Markdown,
follow other writers, chat in real time, and discuss in the forum.

## Stack

- **Backend:** Django 5.2, Django Channels (ASGI + WebSockets)
- **Frontend:** Django templates, Tailwind CSS (CDN), Chart.js
- **Database:** PostgreSQL in production, SQLite for local development
- **Cache / channel layer:** Redis (optional; in-memory fallback)
- **Storage:** WhiteNoise for static files, filesystem for media (swap for S3 in production)

## Features

- Accounts with email-based password reset, avatars, follow/unfollow
- Markdown post editor with syntax-highlighted code blocks, drafts auto-saved to the browser
- Reactions, star ratings + reviews, threaded comments (infinitely nestable)
- `@mentions` in comments with notifications
- Bookmarks, shares, tags, categories
- Real-time direct messaging over WebSockets with typing indicators and read receipts
- Discussion forum with categories, topics, and replies
- Personal dashboard with 30-day engagement chart
- Full-text search across posts, forum topics, and users
- Newsletter subscription
- Dark mode, reading-progress bar, responsive layout
- SEO: sitemap, RSS feed, robots.txt, Open Graph tags
- Moderation: report/flag content, admin resolution workflow
- Rate limiting, honeypot spam protection, CSRF, HSTS in production

## Getting started

### Requirements

- Python 3.10 or newer
- (Optional) Redis if you want multi-worker WebSocket support locally

### Install

```bash
git clone https://github.com/<your-username>/writehub.git
cd writehub

python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate

pip install -r requirements.txt
cp .env.example .env                 # edit values as needed

python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

The site is available at `http://127.0.0.1:8000/` and the admin at `/admin/`.

To seed a demo author and sample posts:

```bash
python manage.py seed_demo_data
```

## Environment variables

| Variable | Description | Default |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Django signing key. **Change in production.** | Insecure dev key |
| `DJANGO_DEBUG` | `True` for local dev, `False` in production | `False` |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames | `127.0.0.1,localhost` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated `https://` origins | — |
| `DATABASE_URL` | Postgres URL. Falls back to SQLite if unset. | — |
| `REDIS_URL` | Enables Redis channel layer for multi-worker WebSockets | — |
| `EMAIL_HOST` / `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD` | SMTP credentials for password reset & contact form | — |

See `.env.example` for the full list.

## Deployment

The project runs on any platform that supports Python ASGI: Render, Railway,
Fly.io, DigitalOcean App Platform, or a VPS with Nginx + Daphne/Uvicorn.

Because the site uses WebSockets for real-time messaging, use an ASGI server
(**Daphne** is included in `requirements.txt`) instead of Gunicorn's default
WSGI worker. The `Procfile` is set up for this.

Typical deployment steps:

1. Push to your host.
2. Set `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS`,
   `DJANGO_CSRF_TRUSTED_ORIGINS`, `DATABASE_URL`.
3. Add `REDIS_URL` if running more than one worker process.
4. Run `python manage.py migrate` and `python manage.py collectstatic --noinput`.
5. Start with `daphne -b 0.0.0.0 -p $PORT writeHub.asgi:application`.

Generate a secure secret key:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

### Media in production

`MEDIA_ROOT` is local by default, but most PaaS filesystems are ephemeral.
For real user uploads, point `DEFAULT_FILE_STORAGE` at S3 (via
`django-storages`) or an equivalent object store.

## Project layout

```
writeHub/
├── blogs/          Posts, profiles, follows, notifications, search, reviews
├── forum/          Categories, topics, replies
├── messaging/      Direct messaging (models, views, WebSocket consumer)
├── templates/      HTML templates (Tailwind via CDN)
├── public/static/  Design assets
├── writeHub/       Project settings, root URLs, ASGI/WSGI entrypoints
├── requirements.txt
├── Procfile
└── .env.example
```

## Testing

```bash
python manage.py test
```

## License

MIT — see [LICENSE](LICENSE).
