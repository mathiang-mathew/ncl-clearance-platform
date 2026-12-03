"""
Saving and removing bank entries.

When office cash goes to the bank (or bank money comes back to the office),
the money leaves one place and arrives in the other. So we record both sides:
the bank entry and a matching cash book entry, linked together.
"""

from django.db import transaction

from .models import BankEntry, CashEntry


@transaction.atomic
def record(entry, with_cash, user):
    entry.recorded_by = user
    if with_cash:
        account = entry.account
        if entry.direction == BankEntry.IN:
            direction, words = CashEntry.OUT, "Paid into"
        else:
            direction, words = CashEntry.IN, "Taken out of"
        entry.cash_entry = CashEntry.objects.create(
            company=account.company,
            day=entry.day,
            direction=direction,
            amount=entry.amount,
            currency=account.currency,
            category="bank",
            description=f"{words} {account}",
            recorded_by=user,
        )
    entry.save()


@transaction.atomic
def remove(entry):
    if entry.cash_entry:
        entry.cash_entry.delete()
    entry.delete()
