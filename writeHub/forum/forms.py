from django import forms

from blogs.forms import HoneypotMixin

from .models import Reply, Topic

TEXT_INPUT = "w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-400 focus:border-transparent"


class TopicForm(HoneypotMixin, forms.ModelForm):
    class Meta:
        model = Topic
        fields = ["category", "title", "body"]
        widgets = {
            "category": forms.Select(attrs={"class": TEXT_INPUT}),
            "title": forms.TextInput(attrs={"class": TEXT_INPUT, "placeholder": "What do you want to discuss?"}),
            "body": forms.Textarea(attrs={"rows": 8, "class": TEXT_INPUT, "placeholder": "Share the details..."}),
        }

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) < 5:
            raise forms.ValidationError("Title must be at least 5 characters long.")
        return title


class ReplyForm(HoneypotMixin, forms.ModelForm):
    class Meta:
        model = Reply
        fields = ["body"]
        widgets = {
            "body": forms.Textarea(attrs={"rows": 3, "class": TEXT_INPUT, "placeholder": "Write a reply..."}),
        }
