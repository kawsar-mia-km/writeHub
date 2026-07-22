"""
ASGI config for writeHub project.

Exposes the ASGI callable as a module-level variable named ``application``.
Regular HTTP requests are handled by Django as usual; WebSocket connections
(used for real-time messaging) are routed to the `messaging` app's consumers.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/asgi/
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'writeHub.settings')

# Must be created before importing anything that touches models/consumers,
# so Django's app registry is populated first.
django_asgi_app = get_asgi_application()

from channels.auth import AuthMiddlewareStack          # noqa: E402
from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402

import messaging.routing  # noqa: E402

application = ProtocolTypeRouter({
    "http": django_asgi_app,
    "websocket": AllowedHostsOriginValidator(
        AuthMiddlewareStack(
            URLRouter(messaging.routing.websocket_urlpatterns)
        )
    ),
})
