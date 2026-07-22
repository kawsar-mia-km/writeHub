from django import forms

from blogs.forms import HoneypotMixin

from .models import Message


class MessageForm(HoneypotMixin, forms.ModelForm):
    class Meta:
        model = Message
        fields = ["body"]
        widgets = {
            "body": forms.Textarea(attrs={
                "rows": 2,
                "class": "w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-400",
                "placeholder": "Write a message...",
            }),
        }
