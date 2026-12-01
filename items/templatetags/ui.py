from django import template
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def icon(name, size=20, cls=""):
    return format_html(
        '<svg class="ic {}" width="{}" height="{}" aria-hidden="true"><use href="#i-{}"></use></svg>',
        cls, size, size, name,
    )


@register.filter
def tone(status):
    """Colour family for a status pill."""
    return {
        "open": "info", "pending": "wait", "claim_pending": "wait",
        "approved": "go", "awaiting_collection": "go",
        "returned": "done", "collected": "done",
        "rejected": "stop", "expired": "stop",
    }.get(status, "quiet")


@register.filter
def is_late(value, days=3):
    """True when a datetime is more than `days` old (used to flag slow claims)."""
    from datetime import timedelta

    from django.utils import timezone

    return bool(value) and value < timezone.now() - timedelta(days=int(days))
