"""
The rules for the cash book, in one place.

1. Every amount in or out is a CashEntry on a day.
2. The balance on a day is everything in minus everything out, up to and including that day.
3. At the end of a day, someone counts the box and closes the day. If the count is
   different from the book, we add a "cash count difference" entry so the book
   matches the box again, and the difference stays visible on the closing.
4. A closed day and every day before it are locked, so nobody can change a day
   after its cash was counted.
"""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from accounts.amounts import format_amount

from .models import CURRENCIES, CashEntry, DailyClosing

ZERO = Decimal("0")


def balance(company, currency, up_to_day):
    totals = company.cash_entries.filter(currency=currency, day__lte=up_to_day).aggregate(
        money_in=Sum("amount", filter=Q(direction=CashEntry.IN)),
        money_out=Sum("amount", filter=Q(direction=CashEntry.OUT)),
    )
    return (totals["money_in"] or ZERO) - (totals["money_out"] or ZERO)


def day_summary(company, day):
    """For each currency: the balance at the start of the day, money in, money out, and the end balance."""
    entries = company.cash_entries.filter(day=day)
    rows = []
    for currency in CURRENCIES:
        start = balance(company, currency, day - timedelta(days=1))
        money_in = entries.filter(currency=currency, direction=CashEntry.IN).aggregate(total=Sum("amount"))["total"] or ZERO
        money_out = entries.filter(currency=currency, direction=CashEntry.OUT).aggregate(total=Sum("amount"))["total"] or ZERO
        rows.append({
            "currency": currency,
            "start": start,
            "money_in": money_in,
            "money_out": money_out,
            "end": start + money_in - money_out,
        })
    return rows


def last_closing(company):
    return company.cash_closings.order_by("-day").first()


def is_locked(company, day):
    """A day is locked once it, or any later day, has been closed."""
    return company.cash_closings.filter(day__gte=day).exists()


def can_record_on(company, day):
    return day <= timezone.localdate() and not is_locked(company, day)


@transaction.atomic
def close_day(company, day, counted_ssp, counted_usd, user, note=""):
    expected_ssp = balance(company, "SSP", day)
    expected_usd = balance(company, "USD", day)

    closing = DailyClosing.objects.create(
        company=company,
        day=day,
        expected_ssp=expected_ssp,
        counted_ssp=counted_ssp,
        expected_usd=expected_usd,
        counted_usd=counted_usd,
        note=note,
        closed_by=user,
    )

    # Make the book match what is really in the box
    for currency, expected, counted in [("SSP", expected_ssp, counted_ssp), ("USD", expected_usd, counted_usd)]:
        difference = counted - expected
        if difference:
            CashEntry.objects.create(
                company=company,
                day=day,
                direction=CashEntry.IN if difference > 0 else CashEntry.OUT,
                amount=abs(difference),
                currency=currency,
                category="count",
                description=f"Counted {format_amount(counted, currency)}, the book said {format_amount(expected, currency)}",
                closing=closing,
                recorded_by=user,
            )
    return closing


@transaction.atomic
def reopen_day(closing):
    """Undo a closing. Its difference entries go with it (see CashEntry.closing)."""
    closing.delete()
