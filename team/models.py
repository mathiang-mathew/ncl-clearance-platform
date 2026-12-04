"""
Things between an agency's managers and its staff:
announcements, leave requests and staff debts (money a staff member borrows
from the company, often paid back from their salary).
"""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from accounts.amounts import format_amount

CURRENCY_CHOICES = [("SSP", "SSP"), ("USD", "USD")]


class Announcement(models.Model):
    """A message from a manager to everyone in the company."""

    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="announcements")
    title = models.CharField(max_length=120)
    message = models.TextField()
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class StaffRequest(models.Model):
    """
    What leave requests and debt requests have in common:
    someone asks, then a manager approves or declines.
    """

    PENDING = "pending"
    APPROVED = "approved"
    DECLINED = "declined"

    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="+")
    person = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    manager_note = models.CharField("note from the manager", max_length=200, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True
        ordering = ["-created_at"]

    @property
    def is_pending(self):
        return self.status == self.PENDING

    def decide(self, approve, manager, note=""):
        self.status = self.APPROVED if approve else self.DECLINED
        self.manager_note = note
        self.decided_by = manager
        self.decided_at = timezone.now()
        self.save()


class LeaveRequest(StaffRequest):
    STATUS_CHOICES = [
        (StaffRequest.PENDING, "Waiting"),
        (StaffRequest.APPROVED, "Approved"),
        (StaffRequest.DECLINED, "Declined"),
    ]
    KIND_CHOICES = [
        ("annual", "Annual leave"),
        ("sick", "Sick leave"),
        ("family", "Family matter"),
        ("other", "Other"),
    ]

    kind = models.CharField("type of leave", max_length=20, choices=KIND_CHOICES, default="annual")
    starts_on = models.DateField("first day away")
    ends_on = models.DateField("last day away")
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=StaffRequest.PENDING)

    def __str__(self):
        return f"{self.person} away {self.starts_on} to {self.ends_on}"

    @property
    def days(self):
        """Calendar days away, counting the first and last day."""
        return (self.ends_on - self.starts_on).days + 1


class DebtRequest(StaffRequest):
    REPAID = "repaid"
    STATUS_CHOICES = [
        (StaffRequest.PENDING, "Waiting"),
        (StaffRequest.APPROVED, "Owing"),
        (StaffRequest.DECLINED, "Declined"),
        (REPAID, "Paid back"),
    ]

    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(1)])
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="SSP")
    reason = models.TextField("what it is for")
    repay_plan = models.CharField("how you will pay it back", max_length=200)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=StaffRequest.PENDING)
    repaid_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.person} borrows {self.amount_display}"

    @property
    def amount_display(self):
        return f"{format_amount(self.amount, self.currency)} {self.currency}"
