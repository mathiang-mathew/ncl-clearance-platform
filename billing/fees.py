"""
The rules for the monthly fee, in one place.

How it works, step by step:
1. When the platform admin approves an agency, its free days start.
   The day they end is saved as `fee_starts_on`.
2. Each payment the admin records adds whole months.
3. `paid_until` is the last day the agency has paid for. We work it out again
   from the payments every time one is added, changed or deleted, so it can
   never drift from what was really paid.
"""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

from django.conf import settings
from django.utils import timezone


def add_months(day, months):
    """3 January plus one month is 3 February. 31 January plus one month is 28 (or 29) February."""
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    last_day_of_month = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day_of_month))


def work_out_paid_until(company):
    if company.fee_starts_on is None:
        return None

    paid_until = company.fee_starts_on
    for payment in company.payments.order_by("paid_on", "pk"):
        # A late payment counts from the day it was paid,
        # so an agency never pays for days after its fee ran out.
        start = max(paid_until, payment.paid_on)
        paid_until = add_months(start, payment.months)
    return paid_until


def refresh_paid_until(company):
    company.paid_until = work_out_paid_until(company)
    # update() saves only this one column and does not touch anything else on the company
    type(company).objects.filter(pk=company.pk).update(paid_until=company.paid_until)


def start_fee(company):
    """Called when an agency is approved for the first time."""
    if company.pays_fee and company.fee_starts_on is None:
        company.fee_starts_on = timezone.localdate() + timedelta(days=settings.FREE_DAYS_FOR_NEW_AGENCIES)


@dataclass
class FeeStatus:
    state: str  # free, not_started, paid, due_soon, late, pause_now
    paid_until: date | None = None
    days: int = 0  # days left before it is due, or days late

    @property
    def pause_after(self):
        """The last day of the grace days. After this the admin should pause access."""
        if self.paid_until is None:
            return None
        return self.paid_until + timedelta(days=settings.FEE_GRACE_DAYS)

    @property
    def needs_attention(self):
        return self.state in ("due_soon", "late", "pause_now")


DUE_SOON_DAYS = 7


def fee_status(company, today=None):
    today = today or timezone.localdate()

    if not company.pays_fee:
        return FeeStatus("free")
    if company.paid_until is None:
        return FeeStatus("not_started")

    days_left = (company.paid_until - today).days
    if days_left >= 0:
        state = "due_soon" if days_left <= DUE_SOON_DAYS else "paid"
        return FeeStatus(state, company.paid_until, days_left)

    days_late = -days_left
    state = "pause_now" if days_late > settings.FEE_GRACE_DAYS else "late"
    return FeeStatus(state, company.paid_until, days_late)


def how_to_pay():
    return settings.FEE_PAYMENT_DETAILS or (
        f"Contact {settings.PLATFORM_OWNER} to pay by bank transfer or mobile money."
    )
