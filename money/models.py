"""
The agency's money: the office cash box, its bank accounts, and the money
field officers carry at the border.

Everything is kept in SSP and USD side by side. We never convert one into the
other, because the rate changes and the agency pays and receives both.
"""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

CURRENCIES = ["SSP", "USD"]
CURRENCY_CHOICES = [(currency, currency) for currency in CURRENCIES]


class CashEntry(models.Model):
    """One amount going into or out of the office cash box."""

    IN = "in"
    OUT = "out"
    DIRECTION_CHOICES = [(IN, "Money in"), (OUT, "Money out")]

    # The first group can be picked by people. The last three are added by the platform
    # itself, from the field ledger, the bank pages and the daily count.
    CATEGORY_CHOICES = [
        ("opening", "Opening balance"),
        ("customer", "Payment from a customer"),
        ("border", "Border charges paid"),
        ("salary", "Salaries"),
        ("office", "Office costs"),
        ("other", "Other"),
        ("field", "Field ledger"),
        ("bank", "Bank"),
        ("count", "Cash count difference"),
    ]
    AUTOMATIC_CATEGORIES = ["field", "bank", "count"]

    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="cash_entries")
    day = models.DateField(default=timezone.localdate)
    direction = models.CharField(max_length=3, choices=DIRECTION_CHOICES)
    amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(0.01)])
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="SSP")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="other")
    description = models.CharField(max_length=200)

    # Set when the daily count added this entry, so reopening the day can remove it again
    closing = models.ForeignKey("DailyClosing", on_delete=models.CASCADE, null=True, blank=True, related_name="+")

    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["day", "created_at", "pk"]
        verbose_name_plural = "cash entries"

    def __str__(self):
        return f"{self.get_direction_display()} {self.amount} {self.currency}: {self.description}"

    @property
    def is_automatic(self):
        return self.category in self.AUTOMATIC_CATEGORIES


class DailyClosing(models.Model):
    """
    The cash count at the end of a day.
    Once a day is closed, that day and every day before it are locked.
    """

    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="cash_closings")
    day = models.DateField()

    # What the book said should be in the box, and what was really counted
    expected_ssp = models.DecimalField(max_digits=14, decimal_places=2)
    counted_ssp = models.DecimalField(max_digits=14, decimal_places=2)
    expected_usd = models.DecimalField(max_digits=14, decimal_places=2)
    counted_usd = models.DecimalField(max_digits=14, decimal_places=2)
    note = models.CharField(max_length=200, blank=True)

    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    closed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-day"]
        constraints = [models.UniqueConstraint(fields=["company", "day"], name="one_closing_per_day")]

    def __str__(self):
        return f"{self.company} closed {self.day}"

    def rows(self):
        """One row per currency, for showing the count in a table."""
        return [
            {"currency": "SSP", "expected": self.expected_ssp, "counted": self.counted_ssp, "difference": self.counted_ssp - self.expected_ssp},
            {"currency": "USD", "expected": self.expected_usd, "counted": self.counted_usd, "difference": self.counted_usd - self.expected_usd},
        ]
