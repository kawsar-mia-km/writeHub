from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Comment, ContactMessage, Post, Profile, Review

TEXT_INPUT = "w-full px-4 py-2.5 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-400 focus:border-transparent"


class HoneypotMixin:
    """
    Simple bot trap: adds an invisible field that real users never fill in
    (it's positioned off-screen with CSS, not type="hidden", since naive bots
    still tend to fill every field they can see in the DOM). If it's filled,
    we silently treat the submission as spam.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["hp_website"] = forms.CharField(
            required=False,
            label="Website",
            widget=forms.TextInput(attrs={
                "style": "position:absolute;left:-9999px;top:-9999px;",
                "tabindex": "-1",
                "autocomplete": "off",
            }),
        )

    def clean_hp_website(self):
        value = self.cleaned_data.get("hp_website")
        if value:
            raise forms.ValidationError("Submission rejected.")
        return value


class RegisterForm(HoneypotMixin, UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs.update({
                "class": TEXT_INPUT,
                "placeholder": field.label,
            })

    def clean_email(self):
        email = self.cleaned_data["email"]
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class LoginForm(forms.Form):
    username = forms.CharField(widget=forms.TextInput(attrs={
        "class": TEXT_INPUT, "placeholder": "Username", "autofocus": True,
    }))
    password = forms.CharField(widget=forms.PasswordInput(attrs={
        "class": TEXT_INPUT, "placeholder": "Password",
    }))
    remember_me = forms.BooleanField(
        required=False,
        label="Remember me",
        widget=forms.CheckboxInput(attrs={"class": "rounded text-blue-600 focus:ring-blue-400"}),
    )


class ProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)

    class Meta:
        model = Profile
        fields = ["bio", "avatar", "profession", "website"]
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 4, "class": TEXT_INPUT, "placeholder": "Tell readers about yourself..."}),
            "profession": forms.TextInput(attrs={"class": TEXT_INPUT, "placeholder": "e.g. Software Engineer"}),
            "website": forms.URLInput(attrs={"class": TEXT_INPUT, "placeholder": "https://your-site.com"}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)
        if user:
            self.fields["first_name"].initial = user.first_name
            self.fields["last_name"].initial = user.last_name
        for name in ("first_name", "last_name"):
            self.fields[name].widget.attrs.update({"class": TEXT_INPUT})

    def clean_avatar(self):
        from .models import validate_image_file
        avatar = self.cleaned_data.get("avatar")
        if avatar and hasattr(avatar, "size"):
            validate_image_file(avatar)
        return avatar


class PostForm(forms.ModelForm):
    tags = forms.CharField(
        required=False,
        label="Tags",
        help_text="Comma-separated, e.g. django, web-dev, tutorial",
        widget=forms.TextInput(attrs={"class": TEXT_INPUT, "placeholder": "django, web-dev, tutorial"}),
    )

    class Meta:
        model = Post
        fields = ["title", "category", "thumbnail", "content", "status"]
        widgets = {
            "title": forms.TextInput(attrs={"class": TEXT_INPUT, "placeholder": "Give your post a compelling title"}),
            "content": forms.Textarea(attrs={"rows": 14, "class": TEXT_INPUT, "placeholder": "Write your story..."}),
            "category": forms.Select(attrs={"class": TEXT_INPUT}),
            "status": forms.Select(attrs={"class": TEXT_INPUT}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["tags"].initial = ", ".join(t.name for t in self.instance.tags.all())

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) < 5:
            raise forms.ValidationError("Title must be at least 5 characters long.")
        return title

    def clean_content(self):
        content = self.cleaned_data["content"].strip()
        if len(content) < 30:
            raise forms.ValidationError("Content is too short. Please write at least 30 characters.")
        return content

    def clean_thumbnail(self):
        from .models import validate_image_file
        thumbnail = self.cleaned_data.get("thumbnail")
        if thumbnail and hasattr(thumbnail, "size"):
            validate_image_file(thumbnail)
        return thumbnail

    def save_tags(self, post):
        from .models import Tag
        names = Tag.parse_tag_string(self.cleaned_data.get("tags", ""))
        tag_objs = []
        for name in names:
            tag, _ = Tag.objects.get_or_create(name__iexact=name, defaults={"name": name})
            tag_objs.append(tag)
        post.tags.set(tag_objs)


class CommentForm(HoneypotMixin, forms.ModelForm):
    parent_id = forms.IntegerField(required=False, widget=forms.HiddenInput())

    class Meta:
        model = Comment
        fields = ["content"]
        widgets = {
            "content": forms.Textarea(attrs={
                "rows": 3,
                "class": TEXT_INPUT,
                "placeholder": "Share your thoughts...",
            }),
        }


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["rating", "body"]
        widgets = {
            "rating": forms.RadioSelect(),
            "body": forms.Textarea(attrs={
                "rows": 3,
                "class": TEXT_INPUT,
                "placeholder": "What did you think of this post? (optional)",
            }),
        }


class ContactForm(HoneypotMixin, forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ["name", "email", "subject", "message"]
        widgets = {
            "name": forms.TextInput(attrs={"class": TEXT_INPUT, "placeholder": "Kawsar Mia"}),
            "email": forms.EmailInput(attrs={"class": TEXT_INPUT, "placeholder": "you@example.com"}),
            "subject": forms.TextInput(attrs={"class": TEXT_INPUT, "placeholder": "How can we help?"}),
            "message": forms.Textarea(attrs={"rows": 5, "class": TEXT_INPUT, "placeholder": "Your message..."}),
        }


class ShareForm(forms.Form):
    caption = forms.CharField(
        required=False,
        max_length=280,
        widget=forms.Textarea(attrs={
            "rows": 2, "class": TEXT_INPUT, "placeholder": "Say something about this post (optional)...",
            "maxlength": "280",
        }),
    )


class ReportForm(forms.Form):
    reason = forms.ChoiceField(
        choices=[
            ("spam", "Spam or advertising"),
            ("harassment", "Harassment or hate speech"),
            ("inappropriate", "Inappropriate content"),
            ("misinformation", "Misinformation"),
            ("other", "Other"),
        ],
        widget=forms.Select(attrs={"class": TEXT_INPUT}),
    )
    details = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 3, "class": TEXT_INPUT, "placeholder": "Any extra details (optional)"}),
    )
