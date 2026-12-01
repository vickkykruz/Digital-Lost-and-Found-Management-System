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
