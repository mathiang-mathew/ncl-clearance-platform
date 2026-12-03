"""
Tests for customers and the charge list. Run them with: python manage.py test
"""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import Company, User

from .models import Charge, Customer

PASSWORD = "Border-post-2026"


def make_company(name):
    return Company.objects.create(name=name, phone="0927000000", address="Nimule", status=Company.APPROVED, pays_fee=False)


def make_user(company, role):
    return User.objects.create_user(
        email=f"{role}@{company.pk}.test", password=PASSWORD, full_name="Test Person", company=company, role=role
    )


class BookTestCase(TestCase):
    def setUp(self):
        self.company = make_company("National Carrier Logistics Ltd")
        self.manager = make_user(self.company, User.MANAGER)
        self.officer = make_user(self.company, User.FIELD_OFFICER)
        self.finance = make_user(self.company, User.FINANCE_OFFICER)
        self.other_company = make_company("Other Agency Ltd")
        self.other_manager = make_user(self.other_company, User.MANAGER)


class CustomerTests(BookTestCase):
    def test_field_officer_adds_a_customer(self):
        self.client.force_login(self.officer)
        self.client.post(reverse("book:customers"), {"name": "Kenyi  Traders", "phone": "0912000000", "town": "Kampala"})
        customer = Customer.objects.get()
        self.assertEqual(customer.name, "Kenyi Traders")  # extra spaces removed
        self.assertEqual(customer.company, self.company)
        self.assertEqual(customer.created_by, self.officer)

    def test_same_name_is_refused_in_one_company_but_fine_in_another(self):
        Customer.objects.create(company=self.company, name="Kenyi Traders")
        self.client.force_login(self.manager)
        response = self.client.post(reverse("book:customers"), {"name": "kenyi traders"})
        self.assertContains(response, "already on your list")

        self.client.force_login(self.other_manager)
        self.client.post(reverse("book:customers"), {"name": "Kenyi Traders"})
        self.assertEqual(Customer.objects.filter(company=self.other_company).count(), 1)

    def test_search_and_separate_companies(self):
        Customer.objects.create(company=self.company, name="Kenyi Traders", town="Kampala")
        Customer.objects.create(company=self.company, name="Lado Hardware", town="Juba")
        theirs = Customer.objects.create(company=self.other_company, name="Secret Client", town="Kampala")

        self.client.force_login(self.officer)
        page = self.client.get(reverse("book:customers"), {"q": "kampala"})
        self.assertContains(page, "Kenyi Traders")
        self.assertNotContains(page, "Lado Hardware")
        self.assertNotContains(page, "Secret Client")
        self.assertEqual(self.client.get(reverse("book:edit_customer", args=[theirs.pk])).status_code, 404)

    def test_only_managers_switch_a_customer_off(self):
        customer = Customer.objects.create(company=self.company, name="Kenyi Traders")
        self.client.force_login(self.officer)
        self.assertEqual(self.client.post(reverse("book:switch_customer", args=[customer.pk])).status_code, 403)

        self.client.force_login(self.manager)
        self.client.post(reverse("book:switch_customer", args=[customer.pk]))
        customer.refresh_from_db()
        self.assertFalse(customer.is_active)


class ChargeTests(BookTestCase):
    def test_finance_officer_adds_a_charge_and_the_amount_is_optional(self):
        self.client.force_login(self.finance)
        self.client.post(reverse("book:charges"), {"name": "Transit fee", "currency": "USD", "usual_amount": "150"})
        self.client.post(reverse("book:charges"), {"name": "Loading", "currency": "SSP", "usual_amount": ""})

        transit = Charge.objects.get(name="Transit fee")
        self.assertEqual(transit.usual_amount, Decimal("150"))
        self.assertIsNone(Charge.objects.get(name="Loading").usual_amount)

    def test_field_officer_sees_charges_but_cannot_change_them(self):
        charge = Charge.objects.create(company=self.company, name="Transit fee", currency="USD", usual_amount=150)
        self.client.force_login(self.officer)
        self.assertContains(self.client.get(reverse("book:charges")), "Transit fee")
        self.assertEqual(self.client.post(reverse("book:charges"), {"name": "New", "currency": "SSP"}).status_code, 403)
        self.assertEqual(self.client.get(reverse("book:edit_charge", args=[charge.pk])).status_code, 403)

    def test_switch_off_and_other_company_cannot_edit(self):
        charge = Charge.objects.create(company=self.company, name="Transit fee", currency="USD")
        self.client.force_login(self.other_manager)
        self.assertEqual(self.client.get(reverse("book:edit_charge", args=[charge.pk])).status_code, 404)

        self.client.force_login(self.manager)
        self.client.post(reverse("book:edit_charge", args=[charge.pk]), {"action": "switch"})
        charge.refresh_from_db()
        self.assertFalse(charge.is_active)

    def test_negative_amount_is_refused(self):
        self.client.force_login(self.manager)
        response = self.client.post(reverse("book:charges"), {"name": "Refund", "currency": "SSP", "usual_amount": "-5"})
        self.assertContains(response, "cannot be below zero")
