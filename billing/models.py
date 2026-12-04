from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone

from accounts.amounts import format_amount

from .fees import refresh_paid_until


def usual_fee():
    return Decimal(settings.MONTHLY_FEE_USD)


class Payment(models.Model):
    """One monthly fee payment from an agency. Only the platform admin records these."""

    USD = "USD"
    SSP = "SSP"
    CURRENCY_CHOICES = [(USD, "US dollars"), (SSP, "South Sudanese pounds")]

    BANK = "bank"
    MOBILE_MONEY = "mobile_money"
    CASH = "cash"
    METHOD_CHOICES = [(BANK, "Bank transfer"), (MOBILE_MONEY, "Mobile money"), (CASH, "Cash")]

    company = models.ForeignKey("accounts.Company", on_delete=models.PROTECT, related_name="payments")
    paid_on = models.DateField(default=timezone.localdate)
    months = models.PositiveSmallIntegerField(
        "months paid for",
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(24)],
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=usual_fee)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default=USD)
    method = models.CharField("paid by", max_length=20, choices=METHOD_CHOICES, default=BANK)
    reference = models.CharField("bank or mobile money reference", max_length=80, blank=True)
    note = models.CharField(max_length=200, blank=True)

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        editable=False,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-paid_on", "-pk"]

    def __str__(self):
        return f"{self.receipt_number} from {self.company}"

    @property
    def receipt_number(self):
        return f"R-{self.pk:05d}" if self.pk else "New"

    @property
    def amount_display(self):
        return f"{format_amount(self.amount, self.currency)} {self.currency}"


# Every time a payment is added, changed or deleted (one at a time or many at once
# in the admin), work out the agency's paid until date again.
@receiver(post_save, sender=Payment)
@receiver(post_delete, sender=Payment)
def payment_changed(sender, instance, **kwargs):
    refresh_paid_until(instance.company)
