"""
Tests for announcements, leave and staff debts. Run them with: python manage.py test
"""

from datetime import date

from django.core import mail
from django.test import TestCase
from django.urls import reverse

from accounts.models import Company, User

from .models import Announcement, DebtRequest, LeaveRequest

PASSWORD = "Border-post-2026"


def make_company(name):
    return Company.objects.create(name=name, phone="0927000000", address="Nimule", status=Company.APPROVED, pays_fee=False)


def make_user(company, role, name):
    email = f"{name.split()[0].lower()}@{company.pk}.test"
    return User.objects.create_user(email=email, password=PASSWORD, full_name=name, company=company, role=role)


class TeamTestCase(TestCase):
    def setUp(self):
        self.company = make_company("National Carrier Logistics Ltd")
        self.manager = make_user(self.company, User.MANAGER, "Adut Manager")
        self.officer = make_user(self.company, User.FIELD_OFFICER, "Wani Officer")

        self.other_company = make_company("Other Agency Ltd")
        self.other_manager = make_user(self.other_company, User.MANAGER, "Other Manager")

    def ask_leave(self, person=None):
        return LeaveRequest.objects.create(
            company=self.company,
            person=person or self.officer,
            starts_on=date(2027, 1, 4),
            ends_on=date(2027, 1, 8),
        )


class AnnouncementTests(TeamTestCase):
    def test_manager_posts_and_everyone_in_the_company_sees_it(self):
        self.client.force_login(self.manager)
        self.client.post(reverse("team:announcements"), {"title": "Border closed Friday", "message": "No trucks cross on Friday."})
        self.assertEqual(Announcement.objects.get().company, self.company)

        self.client.force_login(self.officer)
        self.assertContains(self.client.get(reverse("workspace:home")), "Border closed Friday")

        self.client.force_login(self.other_manager)
        self.assertNotContains(self.client.get(reverse("team:announcements")), "Border closed Friday")

    def test_field_officer_cannot_post(self):
        self.client.force_login(self.officer)
        response = self.client.post(reverse("team:announcements"), {"title": "Hello", "message": "Hi"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Announcement.objects.exists())


class LeaveTests(TeamTestCase):
    def test_staff_asks_and_the_last_day_cannot_be_before_the_first(self):
        self.client.force_login(self.officer)
        response = self.client.post(reverse("team:leave"), {"kind": "annual", "starts_on": "2027-01-08", "ends_on": "2027-01-04"})
        self.assertContains(response, "cannot be before the first day")

        self.client.post(reverse("team:leave"), {"kind": "annual", "starts_on": "2027-01-04", "ends_on": "2027-01-08"})
        leave = LeaveRequest.objects.get()
        self.assertEqual(leave.person, self.officer)
        self.assertEqual(leave.days, 5)

    def test_manager_approves_with_a_note_and_the_person_is_emailed(self):
        leave = self.ask_leave()
        self.client.force_login(self.manager)
        self.assertContains(self.client.get(reverse("workspace:home")), "1 leave request waiting")

        self.client.post(reverse("team:decide_leave", args=[leave.pk]), {"decision": "approve", "note": "Enjoy the rest"})
        leave.refresh_from_db()
        self.assertEqual(leave.status, LeaveRequest.APPROVED)
        self.assertEqual(leave.decided_by, self.manager)
        self.assertEqual(mail.outbox[0].to, [self.officer.email])
        self.assertIn("Enjoy the rest", mail.outbox[0].body)

    def test_nobody_decides_their_own_request(self):
        leave = self.ask_leave(person=self.manager)
        self.client.force_login(self.manager)
        response = self.client.post(reverse("team:decide_leave", args=[leave.pk]), {"decision": "approve"})
        self.assertEqual(response.status_code, 403)

    def test_other_company_and_field_officers_cannot_decide(self):
        leave = self.ask_leave()
        self.client.force_login(self.other_manager)
        self.assertEqual(self.client.post(reverse("team:decide_leave", args=[leave.pk]), {"decision": "approve"}).status_code, 404)

        self.client.force_login(make_user(self.company, User.FINANCE_OFFICER, "Ayen Finance"))
        self.assertEqual(self.client.post(reverse("team:decide_leave", args=[leave.pk]), {"decision": "approve"}).status_code, 403)

        leave.refresh_from_db()
        self.assertTrue(leave.is_pending)

    def test_only_the_person_can_withdraw_and_only_while_waiting(self):
        leave = self.ask_leave()
        self.client.force_login(self.manager)
        self.assertEqual(self.client.post(reverse("team:withdraw_leave", args=[leave.pk])).status_code, 404)

        self.client.force_login(self.officer)
        self.client.post(reverse("team:withdraw_leave", args=[leave.pk]))
        self.assertFalse(LeaveRequest.objects.exists())


class DebtTests(TeamTestCase):
    def test_approve_then_mark_paid_back(self):
        self.client.force_login(self.officer)
        self.client.post(reverse("team:debts"), {
            "amount": "150000", "currency": "SSP", "reason": "School fees", "repay_plan": "From salary over 3 months",
        })
        debt = DebtRequest.objects.get()

        self.client.force_login(self.manager)
        self.client.post(reverse("team:decide_debt", args=[debt.pk]), {"decision": "approve"})
        page = self.client.get(reverse("team:debts"))
        self.assertContains(page, "Still owed to the company")
        self.assertContains(page, '<span class="money">150,000</span> SSP')  # SSP has no cents

        self.client.post(reverse("team:debt_repaid", args=[debt.pk]))
        debt.refresh_from_db()
        self.assertEqual(debt.status, DebtRequest.REPAID)
        self.assertIsNotNone(debt.repaid_at)
