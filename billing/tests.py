"""
Tests for the monthly fee. Run them with: python manage.py test
"""

from datetime import date, timedelta
from io import StringIO

from django.contrib.admin.sites import AdminSite
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core import mail
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.admin import CompanyAdmin, FeeFilter
from accounts.models import Company, User

from .admin import PaymentAdmin
from .fees import add_months, fee_status
from .models import Payment

PASSWORD = "Border-post-2026"


def make_agency(name="Late Payer Ltd", paid_until=None):
    today = timezone.localdate()
    company = Company.objects.create(
        name=name,
        phone="0927000000",
        address="Nimule",
        status=Company.APPROVED,
        approved_at=timezone.now(),
        fee_starts_on=paid_until or today,
        paid_until=paid_until or today,
    )
    User.objects.create_user(
        email=f"manager@{name.split()[0].lower()}.test",
        password=PASSWORD,
        full_name="Akol Manager",
        company=company,
        role=User.MANAGER,
    )
    return company


def admin_request(user=None):
    request = RequestFactory().post("/admin/")
    request.session = {}
    request._messages = FallbackStorage(request)
    request.user = user
    return request


class AddMonthsTests(TestCase):
    def test_same_day_next_month(self):
        self.assertEqual(add_months(date(2027, 1, 3), 1), date(2027, 2, 3))

    def test_end_of_month_does_not_spill_over(self):
        self.assertEqual(add_months(date(2027, 1, 31), 1), date(2027, 2, 28))
        self.assertEqual(add_months(date(2028, 1, 31), 1), date(2028, 2, 29))

    def test_across_the_new_year(self):
        self.assertEqual(add_months(date(2026, 12, 3), 3), date(2027, 3, 3))


class PaidUntilTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.company = make_agency(paid_until=self.today + timedelta(days=5))

    def pay(self, paid_on=None, months=1):
        Payment.objects.create(company=self.company, paid_on=paid_on or self.today, months=months)
        self.company.refresh_from_db()

    def test_paying_early_adds_a_month_to_the_paid_until_date(self):
        self.pay()
        self.assertEqual(self.company.paid_until, add_months(self.today + timedelta(days=5), 1))

    def test_paying_late_counts_from_the_day_paid(self):
        self.company.fee_starts_on = self.today - timedelta(days=10)
        self.company.save()
        self.pay()
        self.assertEqual(self.company.paid_until, add_months(self.today, 1))

    def test_deleting_a_wrong_payment_puts_the_date_back(self):
        self.pay(months=3)
        Payment.objects.all().delete()
        self.company.refresh_from_db()
        self.assertEqual(self.company.paid_until, self.today + timedelta(days=5))


@override_settings(FREE_DAYS_FOR_NEW_AGENCIES=30)
class ApprovalStartsTheFeeTests(TestCase):
    def test_new_agency_gets_its_free_days(self):
        company = Company.objects.create(name="New Agency Ltd", phone="1", address="Nimule")
        CompanyAdmin(Company, AdminSite()).approve_companies(admin_request(), Company.objects.all())
        company.refresh_from_db()
        self.assertEqual(company.fee_starts_on, timezone.localdate() + timedelta(days=30))
        self.assertEqual(company.paid_until, company.fee_starts_on)

    def test_free_workspace_has_no_fee(self):
        company = Company.objects.create(name="National Carrier Logistics Ltd", phone="1", address="Nimule", pays_fee=False)
        CompanyAdmin(Company, AdminSite()).approve_companies(admin_request(), Company.objects.all())
        company.refresh_from_db()
        self.assertIsNone(company.paid_until)
        self.assertEqual(fee_status(company).state, "free")


class RecordPaymentInAdminTests(TestCase):
    def test_receipt_is_emailed_and_admin_is_recorded(self):
        company = make_agency()
        platform_admin = User.objects.create_superuser("admin@platform.test", PASSWORD)
        payment = Payment(company=company, months=2, reference="EQ-778")

        PaymentAdmin(Payment, AdminSite()).save_model(admin_request(platform_admin), payment, None, False)

        self.assertEqual(payment.recorded_by, platform_admin)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(payment.receipt_number, mail.outbox[0].subject)
        self.assertIn("EQ-778", mail.outbox[0].body)


@override_settings(FEE_GRACE_DAYS=7, FEE_REMINDER_DAYS=3)
class LateAgenciesTests(TestCase):
    def setUp(self):
        today = timezone.localdate()
        self.due_soon = make_agency("Soon Ltd", today + timedelta(days=3))
        self.late_today = make_agency("Yesterday Ltd", today - timedelta(days=1))
        self.very_late = make_agency("Very Late Ltd", today - timedelta(days=10))
        self.paused = make_agency("Paused Ltd", today - timedelta(days=1))
        self.paused.status = Company.SUSPENDED
        self.paused.save()

    def test_admin_filter_lists_who_to_pause(self):
        fee_filter = FeeFilter(None, {"fee": ["pause_now"]}, Company, CompanyAdmin)
        listed = fee_filter.queryset(None, Company.objects.all())
        self.assertEqual(list(listed), [self.very_late])

    def test_reminders_go_to_due_soon_and_newly_late_agencies_only(self):
        call_command("send_fee_reminders", stdout=StringIO())
        subjects = sorted(message.subject for message in mail.outbox)
        self.assertEqual(len(subjects), 2)
        self.assertIn("is due on", subjects[0])
        self.assertIn("was due on", subjects[1])
        recipients = {message.to[0] for message in mail.outbox}
        self.assertEqual(recipients, {"manager@soon.test", "manager@yesterday.test"})


class MonthlyFeePageTests(TestCase):
    def setUp(self):
        self.company = make_agency("Late Payer Ltd", timezone.localdate() - timedelta(days=2))
        Payment.objects.create(company=make_agency("Other Agency Ltd"), reference="OTHER-1")
        self.manager = self.company.users.get()

    def test_manager_sees_late_notice_and_only_own_receipts(self):
        # Fee started 80 days ago, one month was paid 40 days ago, so it ran out about 10 days ago
        self.company.fee_starts_on = timezone.localdate() - timedelta(days=80)
        self.company.save()
        Payment.objects.create(company=self.company, paid_on=timezone.localdate() - timedelta(days=40), reference="MINE-1")
        self.client.force_login(self.manager)

        page = self.client.get(reverse("billing:monthly_fee"))
        self.assertContains(page, "MINE-1")
        self.assertNotContains(page, "OTHER-1")
        self.assertContains(page, "Late")

        home = self.client.get(reverse("workspace:home"))
        self.assertContains(home, "Your monthly fee was due on")

    def test_other_roles_cannot_open_the_fee_page(self):
        officer = User.objects.create_user(
            email="field@late.test", password=PASSWORD, full_name="Field", company=self.company, role=User.FIELD_OFFICER
        )
        self.client.force_login(officer)
        self.assertEqual(self.client.get(reverse("billing:monthly_fee")).status_code, 403)
