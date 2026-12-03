"""
Emails agencies about their monthly fee. Run it once a day:

    python manage.py send_fee_reminders

On the server we will set this to run every morning on its own.
It only emails on two exact days, so running it daily never sends the same email twice:
- a few days before the fee is due
- the first day the fee is late
"""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.emails import send_fee_due_soon_email, send_fee_late_email
from accounts.models import Company
from billing.fees import fee_status, how_to_pay


class Command(BaseCommand):
    help = "Email agencies whose monthly fee is due soon or became late today."

    def handle(self, *args, **options):
        today = timezone.localdate()
        paying = Company.objects.filter(status=Company.APPROVED, pays_fee=True)

        due_soon = paying.filter(paid_until=today + timedelta(days=settings.FEE_REMINDER_DAYS))
        for company in due_soon:
            send_fee_due_soon_email(company, how_to_pay())

        # paid_until is the last paid day, so the day after it is the first late day
        late = paying.filter(paid_until=today - timedelta(days=1))
        for company in late:
            send_fee_late_email(company, fee_status(company).pause_after, how_to_pay())

        self.stdout.write(f"Sent {due_soon.count()} due soon and {late.count()} late reminder(s).")
