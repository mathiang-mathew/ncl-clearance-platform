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
    """One kind of fee the agency collects for a truck, like a transit fee or a service charge."""

    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="charges")
    name = models.CharField(max_length=100)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="SSP")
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
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def amount_display(self):
        if self.usual_amount is None:
            return "Changes per truck"
        return f"{self.usual_amount:,.2f} {self.currency}"
