"""
The Business Book: everything about clearing trucks.

For now this holds the two lists the book will use:
- customers (the consignment owners whose goods are on the trucks)
- the agency's charges, with their usual amounts in SSP or USD

The truck records themselves come next, once we have seen
National Carrier Logistics' paper record book.
"""

from django.conf import settings
from django.db import models

from accounts.amounts import format_amount

CURRENCY_CHOICES = [("SSP", "SSP"), ("USD", "USD")]


class Customer(models.Model):
    """A consignment owner: the person or business whose goods are on the truck."""

    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="customers")
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    town = models.CharField("town or country", max_length=80, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Charge(models.Model):
    """
    One kind of fee on a truck, like Arrival, Tariff or Agent Fee.

    Two kinds, as in NimOps:
    - "Once per truck": one value on every truck, typed in with the truck.
      If it is required, the truck's record stays incomplete until it is filled in (0 if none).
    - "Dated entries": added on the truck page whenever they happen, each with its
      own date and remarks, like an E-permit or an adjustment.
    """

    ONCE = "once"
    DATED = "dated"
    KIND_CHOICES = [(ONCE, "Once per truck"), (DATED, "Dated entries, can be added many times")]

    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="charges")
    name = models.CharField(max_length=100)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="SSP")
    kind = models.CharField("how it is filled in", max_length=10, choices=KIND_CHOICES, default=ONCE)
    required = models.BooleanField(
        "needed on every truck",
        default=False,
        help_text="Only for once per truck charges. Type 0 on trucks where it does not apply.",
    )
    sort_order = models.PositiveSmallIntegerField("place in the list", default=0)
    usual_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Leave it empty if the amount changes from truck to truck.",
    )
    notes = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["currency", "sort_order", "name"]

    def __str__(self):
        return f"{self.name} ({self.currency})"

    @property
    def amount_display(self):
        if self.usual_amount is None:
            return "Changes per truck"
        return f"{format_amount(self.usual_amount, self.currency)} {self.currency}"


class Operation(models.Model):
    """
    One clearance operation: a line in the Business Book.
    A truck can have several operations, each with its own reference.

    Charges are what the consignee is asked to pay, payments are what they paid,
    and the difference is what they still owe. SSP and USD are never combined.
    """

    IN_PROGRESS = "in_progress"
    RELEASED = "released"
    ON_HOLD = "on_hold"
    STATUS_CHOICES = [(IN_PROGRESS, "In progress"), (RELEASED, "Released"), (ON_HOLD, "On hold")]

    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="operations")
    number = models.PositiveIntegerField(editable=False)  # 1, 2, 3... for each company
    reference = models.CharField(max_length=30, editable=False)  # like NCL-2026-000012

    day = models.DateField("date")
    truck_number = models.CharField(max_length=50)
    container_number = models.CharField("container no.", max_length=50, blank=True)
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, null=True, blank=True, related_name="operations", verbose_name="consignee"
    )
    goods = models.CharField("type of goods", max_length=200, blank=True)
    facilitator = models.CharField(max_length=120, blank=True)
    comment = models.CharField(max_length=300, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=IN_PROGRESS)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-day", "-number"]
        constraints = [models.UniqueConstraint(fields=["company", "number"], name="one_number_per_operation")]

    def __str__(self):
        return f"{self.reference}, {self.truck_number}"


class OperationCharge(models.Model):
    """
    An amount on an operation. For a once per truck charge there is one of these per truck.
    For a dated charge there can be many, each with its own date and remarks.
    """

    operation = models.ForeignKey(Operation, on_delete=models.CASCADE, related_name="charges")
    charge = models.ForeignKey(Charge, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    # Copied from the charge list, so renaming a charge later does not change old operations
    name = models.CharField(max_length=100)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES)
    amount = models.DecimalField(max_digits=14, decimal_places=2)  # can be below zero for an adjustment
    day = models.DateField("date")
    remarks = models.CharField(max_length=200, blank=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["day", "created_at", "pk"]

    def __str__(self):
        return f"{self.name}: {self.amount} {self.currency}"


class OperationPayment(models.Model):
    """
    Money the consignee paid for an operation. It goes into the office cash box or a
    bank account, so it also has a cash book or bank entry, linked here.
    """

    CASH = "cash"
    BANK = "bank"
    METHOD_CHOICES = [(CASH, "Cash, into the office cash box"), (BANK, "Into a bank account")]

    operation = models.ForeignKey(Operation, on_delete=models.CASCADE, related_name="payments")
    paid_on = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES)
    method = models.CharField("paid by", max_length=10, choices=METHOD_CHOICES, default=CASH)
    reference = models.CharField(max_length=80, blank=True)

    cash_entry = models.OneToOneField(
        "money.CashEntry", on_delete=models.SET_NULL, null=True, blank=True, related_name="truck_payment"
    )
    bank_entry = models.OneToOneField(
        "money.BankEntry", on_delete=models.SET_NULL, null=True, blank=True, related_name="truck_payment"
    )

    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["paid_on", "created_at", "pk"]

    def __str__(self):
        return f"{self.amount} {self.currency} for {self.operation}"


class Bond(models.Model):
    """
    A customs bond, in a register of its own, like NimOps' Bonds Registry.
    A bond holds no amounts. It can be saved as a draft and finished later.
    A truck can have several bonds.
    """

    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="bonds")
    day = models.DateField("date")
    truck_number = models.CharField(max_length=50)
    container_number = models.CharField("container no.", max_length=50, blank=True)
    consignee = models.CharField("consignee name", max_length=150, blank=True)
    goods = models.CharField("goods description", max_length=200, blank=True)
    packages = models.PositiveIntegerField("number of packages", null=True, blank=True)
    cvet_declaration = models.CharField("CVET declaration", max_length=60, blank=True)
    cuda = models.CharField("CUDA/CUDABO", max_length=60, blank=True)
    comment = models.CharField(max_length=300, blank=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Every field except the comment must be filled in for a bond to be complete
    NEEDED_FIELDS = ["container_number", "consignee", "goods", "packages", "cvet_declaration", "cuda"]

    class Meta:
        ordering = ["-day", "-pk"]

    def __str__(self):
        return f"Bond for {self.truck_number}, {self.day}"

    @property
    def is_complete(self):
        return all(getattr(self, name) not in (None, "") for name in self.NEEDED_FIELDS)
