from django.conf import settings
from django.db import models
from django.db.models import Q


class Message(models.Model):
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_messages")
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="received_messages"
    )
    body = models.TextField(max_length=2000)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.sender.username} -> {self.recipient.username}: {self.body[:30]}"

    @staticmethod
    def conversation_between(user_a, user_b):
        return Message.objects.filter(
            Q(sender=user_a, recipient=user_b) | Q(sender=user_b, recipient=user_a)
        ).select_related("sender", "recipient")

    @staticmethod
    def unread_count_for(user):
        return Message.objects.filter(recipient=user, is_read=False).count()
