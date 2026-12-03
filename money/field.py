"""
The rules for the field ledger.

What an officer is holding = what the office gave them
                             minus what they spent at the border
                             minus what they handed back.

Money given and money handed back passes through the office cash box,
so each of those also gets a cash book entry, linked to it.
"""

from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum

from .models import CURRENCIES, CashEntry, FieldEntry


def holding(officer):
    """What this officer is holding, for each currency. Below zero means the agency owes them."""
    result = {}
    for currency in CURRENCIES:
        totals = officer.field_entries.filter(currency=currency).aggregate(
            given=Sum("amount", filter=Q(kind=FieldEntry.GIVEN)),
            used=Sum("amount", filter=Q(kind__in=[FieldEntry.SPENT, FieldEntry.RETURNED])),
        )
        result[currency] = (totals["given"] or Decimal("0")) - (totals["used"] or Decimal("0"))
    return result


@transaction.atomic
def record(entry, user):
    entry.recorded_by = user
    if entry.kind in (FieldEntry.GIVEN, FieldEntry.RETURNED):
        if entry.kind == FieldEntry.GIVEN:
            direction, words = CashEntry.OUT, f"Given to {entry.officer.full_name}"
        else:
            direction, words = CashEntry.IN, f"Handed back by {entry.officer.full_name}"
        entry.cash_entry = CashEntry.objects.create(
            company=entry.company,
            day=entry.day,
            direction=direction,
            amount=entry.amount,
            currency=entry.currency,
            category="field",
            description=f"{words}: {entry.description}",
            recorded_by=user,
        )
    entry.save()


@transaction.atomic
def remove(entry):
    if entry.cash_entry:
        entry.cash_entry.delete()
    entry.delete()
