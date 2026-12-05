"""
Tests for Phase 1: signing up, approval, invitations, roles, and keeping
each company's data away from other companies.

Run them with:  python manage.py test
"""

import io
import re
import shutil
import tempfile
from datetime import timedelta

from django.contrib.admin.sites import AdminSite
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .admin import CompanyAdmin
from .models import Company, Invitation, User

TEST_MEDIA = tempfile.mkdtemp()
PASSWORD = "Border-post-2026"


def make_company(name="National Carrier Logistics Ltd", approved=True):
    return Company.objects.create(
        name=name,
        phone="0927264444",
        address="Abila Road, Nimule",
        status=Company.APPROVED if approved else Company.PENDING,
    )


def make_user(company, role=User.MANAGER, email=None, name="Adut Maker"):
    email = email or f"{role}.{company.pk}@example.com"
    return User.objects.create_user(email=email, password=PASSWORD, full_name=name, company=company, role=role)


def link_from_email(message):
    """Pull the invitation link out of the email body."""
    return re.search(r"http://testserver(/invite/\S+/)", message.body).group(1)


def png_file(size=200, name="logo.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (size, size), "yellow").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class RegisterCompanyTests(TestCase):
    def register(self, **changes):
        data = {
            "company_name": "Nimule Clearing Agency",
            "registration_number": "",
            "phone": "0920000000",
            "address": "Nimule town",
            "full_name": "Deng Garang",
            "email": "Deng@Example.com",
            "password1": PASSWORD,
            "password2": PASSWORD,
        }
        data.update(changes)
        return self.client.post(reverse("accounts:register"), data)

    def test_new_company_waits_for_approval(self):
        response = self.register()
        self.assertRedirects(response, reverse("accounts:waiting"))

        company = Company.objects.get(name="Nimule Clearing Agency")
        manager = User.objects.get(email="deng@example.com")
        self.assertEqual(company.status, Company.PENDING)
        self.assertEqual(manager.company, company)
        self.assertTrue(manager.is_manager)

        # The workspace stays closed until approval
        response = self.client.get(reverse("workspace:home"))
        self.assertRedirects(response, reverse("accounts:waiting"))

    def test_company_name_must_be_new(self):
        make_company("Nimule Clearing Agency")
        response = self.register(company_name="nimule clearing agency")
        self.assertContains(response, "already registered")
        self.assertEqual(Company.objects.count(), 1)

    def test_passwords_must_match(self):
        response = self.register(password2="something-else-2026")
        self.assertContains(response, "The two passwords are different.")
        self.assertFalse(Company.objects.exists())

    def test_admin_approval_opens_the_workspace_and_emails_the_manager(self):
        self.register()
        company = Company.objects.get()

        request = RequestFactory().post("/admin/")
        request.session = {}
        request._messages = FallbackStorage(request)
        CompanyAdmin(Company, AdminSite()).approve_companies(request, Company.objects.all())

        company.refresh_from_db()
        self.assertTrue(company.is_approved)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("approved", mail.outbox[0].subject)

        response = self.client.get(reverse("workspace:home"))
        self.assertEqual(response.status_code, 200)


class SignInTests(TestCase):
    def test_email_is_not_case_sensitive(self):
        company = make_company()
        make_user(company, email="adut@example.com")
        response = self.client.post(reverse("accounts:login"), {"username": "ADUT@example.com", "password": PASSWORD})
        self.assertRedirects(response, reverse("workspace:home"))

    def test_too_many_wrong_passwords_lock_the_email_for_a_while(self):
        from django.core.cache import cache

        cache.clear()
        make_user(make_company(), email="adut@example.com")
        url = reverse("accounts:login")
        for _ in range(5):
            self.client.post(url, {"username": "adut@example.com", "password": "wrong-password"})

        # Even the right password waits now
        response = self.client.post(url, {"username": "adut@example.com", "password": PASSWORD})
        self.assertContains(response, "Too many wrong passwords for this email.")
        self.assertNotIn("_auth_user_id", self.client.session)

        # Once the lock ends, the right password works and the count starts again
        cache.clear()
        response = self.client.post(url, {"username": "adut@example.com", "password": PASSWORD})
        self.assertRedirects(response, reverse("workspace:home"))

    def test_suspended_company_cannot_open_the_workspace(self):
        company = make_company()
        manager = make_user(company)
        company.status = Company.SUSPENDED
        company.save()
        self.client.force_login(manager)
        response = self.client.get(reverse("workspace:home"))
        self.assertRedirects(response, reverse("accounts:waiting"))


class InvitationTests(TestCase):
    def setUp(self):
        self.company = make_company()
        self.manager = make_user(self.company)
        self.client.force_login(self.manager)

    def invite(self, email="field@example.com", role=User.FIELD_OFFICER):
        return self.client.post(reverse("accounts:staff"), {"full_name": "Manytuch Beny", "email": email, "role": role})

    def test_invite_then_join(self):
        self.invite()
        self.assertEqual(len(mail.outbox), 1)
        link = link_from_email(mail.outbox[0])

        # The new person opens the link in their own browser
        self.client.logout()
        response = self.client.post(link, {"password1": PASSWORD, "password2": PASSWORD})
        self.assertRedirects(response, reverse("workspace:home"))

        person = User.objects.get(email="field@example.com")
        self.assertEqual(person.company, self.company)
        self.assertEqual(person.role, User.FIELD_OFFICER)

        # The same link cannot be used again
        self.client.logout()
        response = self.client.get(link)
        self.assertEqual(response.status_code, 410)

    def test_link_is_shown_once_to_the_manager(self):
        self.invite()
        response = self.client.get(reverse("accounts:staff"))
        self.assertContains(response, "/invite/")
        response = self.client.get(reverse("accounts:staff"))
        self.assertNotContains(response, 'id="invite-link"')

    def test_expired_link_does_not_work(self):
        self.invite()
        link = link_from_email(mail.outbox[0])
        Invitation.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        self.client.logout()
        response = self.client.get(link)
        self.assertEqual(response.status_code, 410)
        self.assertContains(response, "expired", status_code=410)

    def test_new_link_replaces_the_old_one(self):
        self.invite()
        old_link = link_from_email(mail.outbox[0])
        invite = Invitation.objects.get()
        self.client.post(reverse("accounts:resend_invite", args=[invite.pk]))
        new_link = link_from_email(mail.outbox[1])

        self.client.logout()
        self.assertEqual(self.client.get(old_link).status_code, 410)
        self.assertEqual(self.client.get(new_link).status_code, 200)

    def test_cancelled_link_does_not_work(self):
        self.invite()
        link = link_from_email(mail.outbox[0])
        invite = Invitation.objects.get()
        self.client.post(reverse("accounts:cancel_invite", args=[invite.pk]))
        self.client.logout()
        self.assertEqual(self.client.get(link).status_code, 410)

    def test_cannot_invite_an_existing_account(self):
        make_user(self.company, role=User.FINANCE_OFFICER, email="finance@example.com")
        response = self.invite(email="Finance@example.com")
        self.assertContains(response, "already has an account")
        self.assertFalse(Invitation.objects.exists())


class RoleTests(TestCase):
    def setUp(self):
        self.company = make_company()
        self.manager = make_user(self.company)
        self.officer = make_user(self.company, role=User.FIELD_OFFICER)

    def test_officers_cannot_open_manager_pages(self):
        self.client.force_login(self.officer)
        self.assertEqual(self.client.get(reverse("accounts:staff")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:company")).status_code, 403)
        self.assertEqual(self.client.get(reverse("workspace:home")).status_code, 200)

    def test_switched_off_staff_cannot_sign_in(self):
        self.client.force_login(self.manager)
        self.client.post(reverse("accounts:switch_staff", args=[self.officer.pk]))
        self.officer.refresh_from_db()
        self.assertFalse(self.officer.is_active)

        self.client.logout()
        response = self.client.post(reverse("accounts:login"), {"username": self.officer.email, "password": PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_manager_cannot_switch_off_themselves(self):
        self.client.force_login(self.manager)
        self.client.post(reverse("accounts:switch_staff", args=[self.manager.pk]))
        self.manager.refresh_from_db()
        self.assertTrue(self.manager.is_active)

    def test_manager_can_change_a_role(self):
        self.client.force_login(self.manager)
        self.client.post(reverse("accounts:change_role", args=[self.officer.pk]), {"role": User.FINANCE_OFFICER})
        self.officer.refresh_from_db()
        self.assertEqual(self.officer.role, User.FINANCE_OFFICER)


class SeparateCompaniesTests(TestCase):
    """A manager at one agency must never reach another agency's people or invitations."""

    def setUp(self):
        self.ncl = make_company("National Carrier Logistics Ltd")
        self.other = make_company("Other Agency Ltd")
        self.ncl_manager = make_user(self.ncl)
        self.other_manager = make_user(self.other)
        self.ncl_officer = make_user(self.ncl, role=User.FIELD_OFFICER)
        self.ncl_invite = Invitation(company=self.ncl, full_name="New Person", email="new@example.com", role=User.FIELD_OFFICER)
        self.ncl_invite.new_link_token()
        self.ncl_invite.save()
        self.client.force_login(self.other_manager)

    def test_staff_page_only_lists_own_company(self):
        response = self.client.get(reverse("accounts:staff"))
        self.assertNotContains(response, self.ncl_officer.email)
        self.assertNotContains(response, "new@example.com")

    def test_cannot_touch_another_company(self):
        urls = [
            reverse("accounts:switch_staff", args=[self.ncl_officer.pk]),
            reverse("accounts:change_role", args=[self.ncl_officer.pk]),
            reverse("accounts:resend_invite", args=[self.ncl_invite.pk]),
            reverse("accounts:cancel_invite", args=[self.ncl_invite.pk]),
        ]
        for url in urls:
            response = self.client.post(url, {"role": User.MANAGER})
            self.assertEqual(response.status_code, 404, url)

        self.ncl_officer.refresh_from_db()
        self.assertTrue(self.ncl_officer.is_active)
        self.assertEqual(self.ncl_officer.role, User.FIELD_OFFICER)


class PausedAccessTests(TestCase):
    """When an agency has not paid, the platform admin pauses it. Its records must stay safe."""

    def setUp(self):
        self.company = make_company("Late Payer Ltd")
        self.company.approved_at = timezone.now() - timedelta(days=60)
        self.company.save()
        self.first_approved = self.company.approved_at
        self.manager = make_user(self.company)
        self.client.force_login(self.manager)

    def run_action(self, action):
        request = RequestFactory().post("/admin/")
        request.session = {}
        request._messages = FallbackStorage(request)
        getattr(CompanyAdmin(Company, AdminSite()), action)(request, Company.objects.all())
        self.company.refresh_from_db()

    def test_pausing_locks_the_workspace_and_emails_the_manager(self):
        self.run_action("suspend_companies")

        self.assertEqual(self.company.status, Company.SUSPENDED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("paused", mail.outbox[0].subject)

        response = self.client.get(reverse("workspace:home"))
        self.assertRedirects(response, reverse("accounts:waiting"))
        response = self.client.get(reverse("accounts:waiting"))
        self.assertContains(response, "Access is paused for Late Payer Ltd")
        self.assertContains(response, "Your records are safe")

    def test_restoring_sends_a_restored_email_not_a_new_approval(self):
        self.run_action("suspend_companies")
        mail.outbox.clear()
        self.run_action("approve_companies")

        self.assertTrue(self.company.is_approved)
        self.assertEqual(self.company.approved_at, self.first_approved)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("restored", mail.outbox[0].subject)
        self.assertEqual(self.client.get(reverse("workspace:home")).status_code, 200)


class BrandingTests(TestCase):
    """A rebrand should only need new settings, images and colours, not template edits."""

    @override_settings(PLATFORM_NAME="Border Desk", PLATFORM_OWNER="Example Owner Ltd")
    def test_name_and_owner_come_from_settings(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, "Sign in | Border Desk")
        self.assertContains(response, "Owned by Example Owner Ltd")
        self.assertNotContains(response, "National Carrier Logistics")


@override_settings(MEDIA_ROOT=TEST_MEDIA)
class CompanyProfileTests(TestCase):
    def setUp(self):
        self.company = make_company()
        self.manager = make_user(self.company)
        self.client.force_login(self.manager)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)

    def test_upload_a_logo(self):
        response = self.client.post(reverse("accounts:company"), {"action": "logo", "logo": png_file()})
        self.assertRedirects(response, reverse("accounts:company"))
        self.company.refresh_from_db()
        self.assertTrue(self.company.logo)

    def test_tiny_logo_is_refused(self):
        response = self.client.post(reverse("accounts:company"), {"action": "logo", "logo": png_file(size=20)})
        self.assertContains(response, "too small")

    def test_name_change_waits_for_approval(self):
        self.client.post(reverse("accounts:company"), {"action": "name", "requested_name": "National Carrier Logistics Limited"})
        self.company.refresh_from_db()
        self.assertEqual(self.company.name, "National Carrier Logistics Ltd")
        self.assertEqual(self.company.requested_name, "National Carrier Logistics Limited")

        request = RequestFactory().post("/admin/")
        request.session = {}
        request._messages = FallbackStorage(request)
        CompanyAdmin(Company, AdminSite()).approve_name_change(request, Company.objects.all())

        self.company.refresh_from_db()
        self.assertEqual(self.company.name, "National Carrier Logistics Limited")
        self.assertEqual(self.company.requested_name, "")


class MoneyFilterTests(TestCase):
    """{{ amount|money }} shows 12,500 with a small raised .50, like a banking app."""

    def render(self, amount, currency=""):
        from django.template import engines

        return engines["django"].from_string("{{ amount|money:currency }}").render({"amount": amount, "currency": currency})

    def test_amounts_get_commas_and_small_cents(self):
        from decimal import Decimal

        self.assertEqual(self.render(Decimal("5216471.18")), '<span class="money">5,216,471<span class="cents">.18</span></span>')
        self.assertEqual(self.render(-2000), '<span class="money">-2,000<span class="cents">.00</span></span>')
        self.assertEqual(self.render(None), "")

    def test_ssp_has_no_cents_but_usd_keeps_them(self):
        from decimal import Decimal

        self.assertEqual(self.render(Decimal("25000.00"), "SSP"), '<span class="money">25,000</span>')
        self.assertEqual(self.render(Decimal("1250.00"), "USD"), '<span class="money">1,250<span class="cents">.00</span></span>')
        # A rare SSP fraction is kept, so totals never look wrong
        self.assertEqual(self.render(Decimal("25000.50"), "SSP"), '<span class="money">25,000<span class="cents">.50</span></span>')


class AdminPagesTests(TestCase):
    """The platform admin's home page and companies list."""

    def setUp(self):
        self.admin = User.objects.create_superuser(email="admin@platform.test", password=PASSWORD, full_name="Platform Admin")
        self.client.force_login(self.admin)
        self.waiting = make_company("Waiting Agency Ltd", approved=False)
        self.late = make_company("Late Agency Ltd")
        self.late.paid_until = timezone.localdate() - timedelta(days=10)
        self.late.save()

    def test_home_counts_what_needs_attention(self):
        from .templatetags.admin_home import admin_summary

        summary = admin_summary()
        self.assertEqual(summary["waiting"], 1)
        self.assertEqual(summary["approved"], 1)
        self.assertEqual(summary["late"], 1)
        self.assertEqual(summary["ready_to_pause"], 1)

        response = self.client.get(reverse("admin:index"))
        self.assertContains(response, "Welcome, Platform")
        self.assertContains(response, "1 ready to pause")
        self.assertContains(response, "Record a payment")

    def test_groups_are_not_shown(self):
        response = self.client.get(reverse("admin:index"))
        self.assertNotContains(response, "Groups")

    def test_company_list_shows_status_and_fee_as_tags(self):
        response = self.client.get(reverse("admin:accounts_company_changelist"))
        self.assertContains(response, "<h1>Companies</h1>", html=True)
        self.assertContains(response, '<span class="tag amber">Waiting for approval</span>', html=True)
        self.assertContains(response, '<span class="tag red">10 days late, pause</span>', html=True)

    def test_name_change_filter_lists_only_requests(self):
        self.late.requested_name = "Prompt Payers Ltd"
        self.late.save()
        response = self.client.get(reverse("admin:accounts_company_changelist") + "?name_change=asked")
        self.assertContains(response, "Late Agency Ltd")
        self.assertNotContains(response, "Waiting Agency Ltd")
