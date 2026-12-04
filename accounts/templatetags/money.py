"""
{{ amount|money }} shows an amount like a banking app: 12,500 with a small raised .50

It is loaded on every page (see TEMPLATES in config/settings.py), so templates
do not need {% load money %}.
"""

from django import template
from django.template.defaultfilters import floatformat
from django.utils.html import format_html

register = template.Library()


@register.filter
def money(amount):
    if amount is None or amount == "":
        return ""
    # floatformat gives "12,500.50": thousands with commas, always two decimals
    text = floatformat(amount, "2g")
    whole, _, cents = text.rpartition(".")
    if not whole:
        return text
    return format_html('<span class="money">{}<span class="cents">.{}</span></span>', whole, cents)
