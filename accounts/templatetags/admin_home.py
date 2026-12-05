"""
The numbers on the admin's home page: who is waiting for approval,
whose monthly fee is late, and what was paid this month.

In a template: {% load admin_home %} then {% admin_summary as summary %}
"""

from django import template
from django.db.models import Sum
from django.utils import timezone

from accounts.models import Company
from billing.fees import fee_status
from billing.models import Payment

register = template.Library()


@register.simple_tag
def admin_summary():
    today = timezone.localdate()
    approved = Company.objects.filter(status=Company.APPROVED)

    # Count the approved agencies by where their fee stands
    late = 0
    ready_to_pause = 0
    due_soon = 0
    for company in approved:
        state = fee_status(company, today).state
        if state == "pause_now":
            ready_to_pause += 1
        elif state == "late":
            late += 1
        elif state == "due_soon":
            due_soon += 1

    paid_this_month = Payment.objects.filter(paid_on__year=today.year, paid_on__month=today.month)

    return {
        "today": today,
        "waiting": Company.objects.filter(status=Company.PENDING).count(),
        "name_changes": Company.objects.exclude(requested_name="").count(),
        "approved": approved.count(),
        "paused": Company.objects.filter(status=Company.SUSPENDED).count(),
        "late": late + ready_to_pause,
        "ready_to_pause": ready_to_pause,
        "due_soon": due_soon,
        "payments": paid_this_month.count(),
        # One line per currency. SSP and USD are never added together.
        "paid": paid_this_month.values("currency").annotate(total=Sum("amount")).order_by("currency"),
    }
