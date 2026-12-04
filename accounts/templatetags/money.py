"""
{{ amount|money:"USD" }} shows an amount like a banking app: 12,500 with a small raised .50
{{ amount|money:"SSP" }} shows SSP without cents: 25,000 (see accounts/amounts.py)

It is loaded on every page (see TEMPLATES in config/settings.py), so templates
do not need {% load money %}.
"""

from django import template
from django.utils.html import format_html

from accounts.amounts import format_amount

register = template.Library()


@register.filter
def money(amount, currency=""):
    if amount is None or amount == "":
        return ""
    whole, point, cents = format_amount(amount, currency).partition(".")
    if not point:
        return format_html('<span class="money">{}</span>', whole)
    return format_html('<span class="money">{}<span class="cents">.{}</span></span>', whole, cents)
