from django import template
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.utils.html import format_html

register = template.Library()

_http_url = URLValidator(schemes=["http", "https"])


@register.filter
def location_display(location):
    """A valid http(s) meeting link becomes a safe link; anything else is text.

    Both are escaped. The link opens in a new tab without giving that page
    access to this one.
    """
    value = (location or "").strip()
    try:
        _http_url(value)
    except ValidationError:
        return value
    return format_html(
        '<a href="{}" class="link link-primary break-all" target="_blank" '
        'rel="noopener noreferrer">{}</a>',
        value,
        value,
    )
