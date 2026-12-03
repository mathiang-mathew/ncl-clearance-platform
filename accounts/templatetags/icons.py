"""
{% icon "group" %} draws the icon saved in static/icons/group.svg.

The icons are Google's Material Symbols, kept as small SVG files in our own project.
They are drawn straight into the page, so they show even on a weak connection.

To add a new icon: download its .svg from fonts.google.com/icons
(Outlined style) and save it in static/icons/.
"""

import re
from functools import lru_cache

from django import template
from django.conf import settings
from django.utils.safestring import mark_safe

register = template.Library()

ICON_FOLDER = settings.BASE_DIR / "static" / "icons"


@lru_cache
def read_icon(name):
    # Only plain names like "check_circle", so nobody can read other files
    if not re.fullmatch(r"[a-z0-9_]+", name):
        raise ValueError(f"Bad icon name: {name}")

    svg = (ICON_FOLDER / f"{name}.svg").read_text()

    # Let our CSS decide the size and colour of every icon
    return svg.replace('width="48" height="48"', 'class="icon" aria-hidden="true" fill="currentColor"', 1)


@register.simple_tag
def icon(name):
    return mark_safe(read_icon(name))
