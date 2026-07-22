def notifications_context(request):
    """Expose unread notification & message counts to every template (used in the navbar)."""
    if not request.user.is_authenticated:
        return {}

    from .models import Notification

    unread_notifications = Notification.objects.filter(recipient=request.user, is_read=False).count()

    try:
        from messaging.models import Message
        unread_messages = Message.unread_count_for(request.user)
    except Exception:
        unread_messages = 0

    return {
        "unread_notifications_count": unread_notifications,
        "unread_messages_count": unread_messages,
    }
