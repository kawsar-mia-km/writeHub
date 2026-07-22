from django.contrib import messages as flash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Max, Q
from django.shortcuts import get_object_or_404, redirect, render

from .forms import MessageForm
from .models import Message

from blogs.throttle import is_rate_limited


@login_required
def inbox(request):
    user = request.user
    partner_ids = Message.objects.filter(Q(sender=user) | Q(recipient=user)).values_list(
        "sender_id", "recipient_id"
    )
    other_ids = set()
    for sender_id, recipient_id in partner_ids:
        other_ids.add(recipient_id if sender_id == user.id else sender_id)

    conversations = []
    for other_id in other_ids:
        other_user = User.objects.filter(pk=other_id).first()
        if not other_user:
            continue
        thread = Message.conversation_between(user, other_user)
        last_message = thread.order_by("-created_at").first()
        unread = thread.filter(recipient=user, is_read=False).count()
        conversations.append({"user": other_user, "last_message": last_message, "unread": unread})

    conversations.sort(key=lambda c: c["last_message"].created_at if c["last_message"] else 0, reverse=True)

    return render(request, "messaging/inbox.html", {"conversations": conversations})


@login_required
def conversation(request, username):
    other_user = get_object_or_404(User, username=username)
    if other_user == request.user:
        flash.error(request, "You can't message yourself.")
        return redirect("messaging:inbox")

    if request.method == "POST":
        if is_rate_limited(f"message_send:{request.user.id}", limit=30, window_seconds=300):
            flash.error(request, "You're sending messages too quickly. Please slow down.")
            return redirect("messaging:conversation", username=username)

        form = MessageForm(request.POST)
        if form.is_valid():
            message = form.save(commit=False)
            message.sender = request.user
            message.recipient = other_user
            message.save()

            from blogs.models import Notification
            Notification.notify(
                recipient=other_user,
                actor=request.user,
                notification_type="message",
                text=f"{request.user.username} sent you a message.",
                url=f"/messages/{request.user.username}/",
            )
            return redirect("messaging:conversation", username=username)
    else:
        form = MessageForm()

    thread = Message.conversation_between(request.user, other_user)
    thread.filter(recipient=request.user, is_read=False).update(is_read=True)

    return render(request, "messaging/conversation.html", {
        "other_user": other_user,
        "thread": thread,
        "form": form,
    })
