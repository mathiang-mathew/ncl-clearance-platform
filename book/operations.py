"""
The rules for the Business Book, in one place.

1. Each operation gets the next number in its company's book, and a reference
   like NCL-2026-000012 (company letters, year, number).
2. Charges are what the consignee is asked to pay. Payments are what they paid.
   What they owe is charges minus payments, kept per currency (SSP and USD).
3. A record is complete when every required "once per truck" charge has a value.
4. A consignee payment goes somewhere real: into the office cash box (a cash book
   entry) or into a bank account (a bank entry). Both are linked to the payment,
   so removing a wrong payment removes them too.
"""

from decimal import Decimal

from django.db import transaction
from django.db.models import DecimalField, Max, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from accounts.models import Company
from money.models import CURRENCIES, BankEntry, CashEntry

from .models import Charge, OperationCharge, OperationPayment

ZERO = Decimal("0")
MONEY = DecimalField(max_digits=14, decimal_places=2)

# Words that do not count when making a company's letters: "National Carrier Logistics Ltd" gives NCL
SMALL_WORDS = {"ltd", "limited", "co", "company", "and", "&", "of", "the", "plc"}


def company_code(company):
    letters = [word[0] for word in company.name.split() if word.lower().strip(".,") not in SMALL_WORDS and word[0].isalnum()]
    return ("".join(letters) or "OP")[:5].upper()


@transaction.atomic
def create(operation, company, user):
    # Lock the company row for a moment, so two people saving at once never get the same number
    Company.objects.select_for_update().get(pk=company.pk)
    last = company.operations.aggregate(last=Max("number"))["last"] or 0
    operation.company = company
    operation.number = last + 1
    operation.reference = f"{company_code(company)}-{operation.day.year}-{operation.number:06d}"
    operation.created_by = user
    operation.save()
    return operation


@transaction.atomic
def save_once_charges(operation, values, user):
    """
    Saves the "once per truck" charges typed in with an operation.
    values is {charge: amount or None}. An empty box removes that charge from the operation.
    """
    for charge, amount in values.items():
        existing = operation.charges.filter(charge=charge).first()
        if amount is None:
            if existing:
                existing.delete()
        elif existing:
            existing.amount = amount
            existing.day = operation.day
            existing.save()
        else:
            OperationCharge.objects.create(
                operation=operation,
                charge=charge,
                name=charge.name,
                currency=charge.currency,
                amount=amount,
                day=operation.day,
                created_by=user,
            )


def required_charges(company):
    return company.charges.filter(is_active=True, kind=Charge.ONCE, required=True)


def missing_counts(company, operations):
    """For each operation in a list: how many required charges are still empty. {operation id: count}"""
    required = set(required_charges(company).values_list("pk", flat=True))
    filled = {}
    rows = OperationCharge.objects.filter(operation__in=operations, charge_id__in=required).values_list("operation_id", "charge_id")
    for operation_id, charge_id in rows:
        filled.setdefault(operation_id, set()).add(charge_id)
    return {operation.pk: len(required - filled.get(operation.pk, set())) for operation in operations}


def _total(model, currency):
    """The total of one currency for each operation, worked out inside the database."""
    rows = (
        model.objects.filter(operation=OuterRef("pk"), currency=currency)
        .values("operation")
        .annotate(total=Sum("amount"))
        .values("total")
    )
    return Coalesce(Subquery(rows, output_field=MONEY), Value(ZERO), output_field=MONEY)


def with_totals(operations):
    """Adds charged and paid in SSP and USD to every operation in a list."""
    for currency in CURRENCIES:
        key = currency.lower()
        operations = operations.annotate(**{
            f"charged_{key}": _total(OperationCharge, currency),
            f"paid_{key}": _total(OperationPayment, currency),
        })
    return operations


def money_rows(operation):
    """For one operation: per currency, what was charged, paid, still owed, and spent at the border."""
    rows = []
    for currency in CURRENCIES:
        charged = operation.charges.filter(currency=currency).aggregate(t=Sum("amount"))["t"] or ZERO
        paid = operation.payments.filter(currency=currency).aggregate(t=Sum("amount"))["t"] or ZERO
        spent = operation.field_entries.filter(currency=currency, kind="spent").aggregate(t=Sum("amount"))["t"] or ZERO
        owed = charged - paid
        rows.append({"currency": currency, "charged": charged, "paid": paid, "owed": owed, "plain": abs(owed), "spent": spent})
    return rows


def owed_by_customers(company):
    """What all consignees still owe the agency, per currency."""
    result = {}
    for currency in CURRENCIES:
        charged = OperationCharge.objects.filter(operation__company=company, currency=currency).aggregate(t=Sum("amount"))["t"] or ZERO
        paid = OperationPayment.objects.filter(operation__company=company, currency=currency).aggregate(t=Sum("amount"))["t"] or ZERO
        result[currency] = charged - paid
    return result


@transaction.atomic
def record_payment(payment, user, bank_account=None):
    operation = payment.operation
    who = operation.customer.name if operation.customer else "Consignee"
    words = f"{who} paid for {operation.truck_number} ({operation.reference})"
    payment.received_by = user

    if payment.method == OperationPayment.CASH:
        payment.cash_entry = CashEntry.objects.create(
            company=operation.company,
            day=payment.paid_on,
            direction=CashEntry.IN,
            amount=payment.amount,
            currency=payment.currency,
            category="truck",
            description=words,
            recorded_by=user,
        )
    else:
        payment.bank_entry = BankEntry.objects.create(
            account=bank_account,
            day=payment.paid_on,
            direction=BankEntry.IN,
            amount=payment.amount,
            description=words,
            reference=payment.reference,
            recorded_by=user,
        )
    payment.save()


@transaction.atomic
def remove_payment(payment):
    if payment.cash_entry:
        payment.cash_entry.delete()
    if payment.bank_entry:
        payment.bank_entry.delete()
    payment.delete()


# The charges NimOps uses at Nimule, so an agency can start with them in one click.
# (name, currency, kind, required)
STANDARD_CHARGES = [
    ("Arrival", "SSP", Charge.ONCE, True),
    ("Verification", "SSP", Charge.ONCE, True),
    ("Tariff", "SSP", Charge.ONCE, True),
    ("Accounts Department Stamp Fee", "SSP", Charge.ONCE, True),
    ("Parking Fee", "SSP", Charge.ONCE, True),
    ("Admin Release", "SSP", Charge.ONCE, True),
    ("Commerce", "SSP", Charge.ONCE, True),
    ("SSNBS", "SSP", Charge.ONCE, True),
    ("Eco-Security", "SSP", Charge.ONCE, True),
    ("Customs Security", "SSP", Charge.ONCE, True),
    ("Main Customs Gate", "SSP", Charge.ONCE, True),
    ("Rock City Customs", "SSP", Charge.ONCE, True),
    ("Rock City Security", "SSP", Charge.ONCE, True),
    ("Jebel Customs", "SSP", Charge.ONCE, True),
    ("Jebel Security", "SSP", Charge.ONCE, True),
    ("ETAX Security", "SSP", Charge.ONCE, True),
    ("Others", "SSP", Charge.ONCE, False),
    ("E-permit", "SSP", Charge.DATED, False),
    ("Adjustment", "SSP", Charge.DATED, False),
    ("E-permit", "USD", Charge.DATED, False),
    ("SSNBS COC", "USD", Charge.DATED, False),
    ("Agent Fee", "USD", Charge.DATED, False),
    ("Weighbridge", "USD", Charge.DATED, False),
    ("Vehicle Registration Fees", "USD", Charge.DATED, False),
    ("Others", "USD", Charge.DATED, False),
]


def load_standard_charges(company):
    """Adds the standard charges a company does not have yet. Returns how many were added."""
    added = 0
    for place, (name, currency, kind, required) in enumerate(STANDARD_CHARGES, start=1):
        if company.charges.filter(name__iexact=name, currency=currency).exists():
            continue
        Charge.objects.create(
            company=company, name=name, currency=currency, kind=kind, required=required, sort_order=place
        )
        added += 1
    return added
