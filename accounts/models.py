import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class Company(models.Model):
    """
    A clearing agency that uses the platform.
    Every record we add later (trucks, cash, bonds) belongs to one company,
    and staff only ever see their own company's records.
    """

    PENDING = "pending"
    APPROVED = "approved"
    SUSPENDED = "suspended"
    STATUS_CHOICES = [
        (PENDING, "Waiting for approval"),
        (APPROVED, "Approved"),
        (SUSPENDED, "Suspended"),
    ]

    name = models.CharField("registered name", max_length=150, unique=True)
    registration_number = models.CharField(max_length=60, blank=True)
    phone = models.CharField(max_length=40)
    address = models.CharField(max_length=200)
    email = models.EmailField("contact email", blank=True)
    logo = models.ImageField(upload_to="logos/", blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=PENDING)

    # A new registered name waits here until the platform admin approves it
    requested_name = models.CharField(max_length=150, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    # The monthly fee (see billing/). National Carrier Logistics' own workspace does not pay.
    pays_fee = models.BooleanField("pays the monthly fee", default=True)
    fee_starts_on = models.DateField(
        null=True,
        blank=True,
        help_text="The day its free days end. Set when the company is approved.",
    )
    # Worked out from fee_starts_on and the payments. Never typed in by hand.
    paid_until = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name_plural = "companies"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def is_approved(self):
        return self.status == self.APPROVED

    def managers(self):
        return self.users.filter(role=User.MANAGER, is_active=True)


class UserManager(BaseUserManager):
    """Creates users who sign in with their email address instead of a username."""

    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Every user needs an email address.")
        email = email.strip().lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        # The platform admin (us). They have no company and use /admin/.
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self.create_user(email, password, **extra_fields)

    def get_by_natural_key(self, email):
        # So "Name@Gmail.com" and "name@gmail.com" are the same person at sign in
        return self.get(email__iexact=email)


class User(AbstractUser):
    """Someone who signs in: a manager, field officer or finance officer of a company."""

    MANAGER = "manager"
    FIELD_OFFICER = "field_officer"
    FINANCE_OFFICER = "finance_officer"
    ROLE_CHOICES = [
        (MANAGER, "Manager"),
        (FIELD_OFFICER, "Field officer"),
        (FINANCE_OFFICER, "Finance officer"),
    ]

    # We use one full name and the email, so these Django defaults are switched off
    username = None
    first_name = None
    last_name = None

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=120)
    company = models.ForeignKey(
        Company,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="users",
    )
    role = models.CharField(max_length=30, choices=ROLE_CHOICES, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    objects = UserManager()

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name or self.email

    def get_full_name(self):
        return self.full_name

    def get_short_name(self):
        return self.full_name.split(" ")[0] if self.full_name else self.email

    @property
    def is_manager(self):
        return self.role == self.MANAGER


def hash_token(raw_token):
    """We only keep a fingerprint of each invite link, never the link itself."""
    return hashlib.sha256(raw_token.encode()).hexdigest()


def invite_expiry():
    return timezone.now() + timedelta(days=settings.INVITE_DAYS)


class Invitation(models.Model):
    """
    A one-time link a manager sends to a new staff member.
    The staff member opens it, sets a password and joins the company.
    """

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="invitations")
    full_name = models.CharField(max_length=120)
    email = models.EmailField()
    role = models.CharField(max_length=30, choices=User.ROLE_CHOICES)
    token_hash = models.CharField(max_length=64, unique=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=invite_expiry)
    accepted_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.full_name} ({self.email})"

    def new_link_token(self):
        """
        Make a fresh secret for the link and give it back.
        The old link stops working, and the clock starts again.
        """
        raw_token = secrets.token_urlsafe(32)
        self.token_hash = hash_token(raw_token)
        self.expires_at = invite_expiry()
        return raw_token

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @property
    def is_open(self):
        """True while the link can still be used."""
        return self.accepted_at is None and self.cancelled_at is None and not self.is_expired
