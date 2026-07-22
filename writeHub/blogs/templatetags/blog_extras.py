"""Template filters for rendering rich content.

- markdownify: Markdown -> sanitised HTML (Bleach allow-list)
- mentionify:  Turn @username into a link
"""

import re

import bleach
import markdown as md
from django import template
from django.urls import reverse
from django.utils.safestring import mark_safe

register = template.Library()

# Allow-list of HTML tags kept after Markdown conversion.

_ALLOWED_TAGS = [
    "p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6",
    "strong", "b", "em", "i", "u", "s", "del", "mark", "sub", "sup",
    "ul", "ol", "li",
    "a", "img",
    "blockquote", "code", "pre", "kbd",
    "table", "thead", "tbody", "tr", "th", "td",
    "div", "span",  # needed for codehilite wrapping
]

_ALLOWED_ATTRS = {
    "a": ["href", "title", "rel"],
    "img": ["src", "alt", "title", "width", "height"],
    "code": ["class"],
    "pre": ["class"],
    "span": ["class"],   # pygments span.k, span.n, etc.
    "div": ["class"],    # codehilite wrapper
    "th": ["align"],
    "td": ["align"],
}


@register.filter
def markdownify(value):
    """Render Markdown text to safe HTML."""
    if not value:
        return ""

    html = md.markdown(
        value,
        extensions=[
            "fenced_code",         # ```python ... ```
            "codehilite",          # syntax highlighting via Pygments
            "tables",              # GFM-style tables
            "nl2br",               # single \n -> <br>
            "sane_lists",          # cleaner list handling
        ],
        extension_configs={
            "codehilite": {"css_class": "codehilite", "guess_lang": False},
        },
        output_format="html5",
    )

    # Open external links in a new tab.
    cleaned = bleach.clean(html, tags=_ALLOWED_TAGS, attributes=_ALLOWED_ATTRS, strip=True)
    cleaned = bleach.linkify(
        cleaned,
        callbacks=[bleach.callbacks.nofollow, bleach.callbacks.target_blank],
    )
    return mark_safe(cleaned)


# --- @mentions --------------------------------------------------------------
# Match @username (3-30 word chars). Not preceded by another word char
# so we don't match inside emails.
_MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9_]{3,30})")


def _extract_mention_usernames(text):
    if not text:
        return []
    return list({m.group(1) for m in _MENTION_RE.finditer(text)})


@register.filter
def mentionify(value):
    """Turn @username into a linked span. Safe to chain after |markdownify."""
    if not value:
        return ""

    from django.contrib.auth.models import User

    usernames = _extract_mention_usernames(str(value))
    if not usernames:
        return value

    # Only link usernames that actually exist -- typos stay as plain text.
    real = set(User.objects.filter(username__in=usernames).values_list("username", flat=True))

    def _sub(match):
        name = match.group(1)
        if name not in real:
            return match.group(0)
        url = reverse("author_profile", kwargs={"username": name})
        return f'<a href="{url}" class="text-blue-600 hover:underline font-medium">@{name}</a>'

    return mark_safe(_MENTION_RE.sub(_sub, str(value)))



def get_mentioned_usernames(text):
    return _extract_mention_usernames(text)
