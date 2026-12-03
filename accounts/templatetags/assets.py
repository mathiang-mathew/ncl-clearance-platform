"""
{% asset "css/app.css" %} gives the file's address with a version number on the end,
like /static/css/app.css?v=1764772800.

The number is the time the file was last changed. Browsers keep a saved copy of CSS
and JavaScript files, so without it people can see an old design after an update
until they force a refresh. With it, a changed file has a new address and the
browser fetches it again.
"""

import os

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def asset(path):
    url = static(path)
    found = finders.find(path)
    if not found:
        return url
    return f"{url}?v={int(os.path.getmtime(found))}"
