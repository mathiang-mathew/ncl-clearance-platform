"""
Tests for the agency's money. Run them with: python manage.py test
"""

from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse, reverse_lazy
from django.utils import timezone

from accounts.models import Company, User

from . import cash, field
from .models import BankAccount, BankEntry, CashEntry, FieldEntry

PASSWORD = "Border-post-2026"


def make_company(name):
    return Company.objects.create(name=name, phone="0927000000", address="Nimule", status=Company.APPROVED, pays_fee=False)


def make_user(company, role):
    return User.objects.create_user(
        email=f"{role}@{company.pk}.test", password=PASSWORD, full_name=f"Test {role}", company=company, role=role
    )


class MoneyTestCase(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.yesterday = self.today - timedelta(days=1)
        self.company = make_company("National Carrier Logistics Ltd")
        self.manager = make_user(self.company, User.MANAGER)
        self.finance = make_user(self.company, User.FINANCE_OFFICER)
        self.officer = make_user(self.company, User.FIELD_OFFICER)
        self.other_company = make_company("Other Agency Ltd")
        self.other_finance = make_user(self.other_company, User.FINANCE_OFFICER)

    def add(self, direction, amount, currency="SSP", day=None, company=None):
        return CashEntry.objects.create(
            company=company or self.company,
            day=day or self.today,
            direction=direction,
            amount=Decimal(amount),
            currency=currency,
            description="Test",
        )

    def cash_url(self, day):
        return f"{reverse('money:cash_book')}?day={day.isoformat()}"


class CashBookTests(MoneyTestCase):
    def test_balances_are_kept_per_currency(self):
        self.add("in", "500000", day=self.yesterday)
        self.add("out", "120000")
        self.add("in", "300", currency="USD")
        summary = {row["currency"]: row for row in cash.day_summary(self.company, self.today)}

        self.assertEqual(summary["SSP"]["start"], Decimal("500000"))
        self.assertEqual(summary["SSP"]["end"], Decimal("380000"))
        self.assertEqual(summary["USD"]["end"], Decimal("300"))

    def test_finance_officer_adds_an_entry_for_the_day(self):
        self.client.force_login(self.finance)
        self.client.post(self.cash_url(self.today), {
            "direction": "in", "amount": "250000", "currency": "SSP", "category": "customer", "description": "Kenyi Traders paid",
        })
        entry = CashEntry.objects.get()
        self.assertEqual(entry.day, self.today)
        self.assertEqual(entry.recorded_by, self.finance)

    def test_automatic_kinds_cannot_be_picked_by_hand(self):
        self.client.force_login(self.finance)
        response = self.client.post(self.cash_url(self.today), {
            "direction": "in", "amount": "5", "currency": "SSP", "category": "count", "description": "Sneaky",
        })
        self.assertContains(response, "Select a valid choice")
        self.assertFalse(CashEntry.objects.exists())

    def test_field_officers_and_other_companies_stay_out(self):
        entry = self.add("in", "100")
        self.client.force_login(self.officer)
        self.assertEqual(self.client.get(reverse("money:cash_book")).status_code, 403)

        self.client.force_login(self.other_finance)
        self.assertNotContains(self.client.get(reverse("money:cash_book")), "100.00")
        self.assertEqual(self.client.post(reverse("money:delete_cash_entry", args=[entry.pk])).status_code, 404)


class DailyClosingTests(MoneyTestCase):
    def test_closing_records_the_difference_and_the_book_then_matches_the_box(self):
        self.add("in", "100000")
        self.client.force_login(self.finance)
        self.client.post(self.cash_url(self.today), {"action": "close", "counted_ssp": "95000", "counted_usd": "0"})

        closing = self.company.cash_closings.get()
        self.assertEqual(closing.expected_ssp, Decimal("100000"))
        self.assertEqual(closing.counted_ssp, Decimal("95000"))
        self.assertEqual(cash.balance(self.company, "SSP", self.today), Decimal("95000"))
        self.assertTrue(CashEntry.objects.filter(category="count", direction="out", amount=5000).exists())

    def test_a_closed_day_and_the_days_before_it_are_locked(self):
        old_entry = self.add("in", "100", day=self.yesterday - timedelta(days=1))
        cash.close_day(self.company, self.yesterday, Decimal("100"), Decimal("0"), self.finance)

        self.client.force_login(self.finance)
        self.client.post(self.cash_url(self.yesterday), {
            "direction": "in", "amount": "50", "currency": "SSP", "category": "other", "description": "Late",
        })
        self.client.post(reverse("money:delete_cash_entry", args=[old_entry.pk]))
        self.assertEqual(CashEntry.objects.count(), 1)

        # Today is still open
        self.client.post(self.cash_url(self.today), {
            "direction": "in", "amount": "50", "currency": "SSP", "category": "other", "description": "Fine",
        })
        self.assertEqual(CashEntry.objects.count(), 2)

    def test_only_a_manager_reopens_and_the_difference_goes_with_it(self):
        self.add("in", "100")
        cash.close_day(self.company, self.today, Decimal("90"), Decimal("0"), self.finance)
        reopen_url = reverse("money:reopen_day", args=[self.today.isoformat()])

        self.client.force_login(self.finance)
        self.assertEqual(self.client.post(reopen_url).status_code, 403)

        self.client.force_login(self.manager)
        self.client.post(reopen_url)
        self.assertFalse(self.company.cash_closings.exists())
        self.assertFalse(CashEntry.objects.filter(category="count").exists())
        self.assertEqual(cash.balance(self.company, "SSP", self.today), Decimal("100"))

    def test_only_the_latest_closed_day_can_be_reopened_first(self):
        cash.close_day(self.company, self.yesterday, Decimal("0"), Decimal("0"), self.finance)
        cash.close_day(self.company, self.today, Decimal("0"), Decimal("0"), self.finance)
        self.client.force_login(self.manager)
        response = self.client.post(reverse("money:reopen_day", args=[self.yesterday.isoformat()]))
        self.assertEqual(response.status_code, 403)


class BankTests(MoneyTestCase):
    def setUp(self):
        super().setUp()
        self.account = BankAccount.objects.create(
            company=self.company, bank_name="Equity Bank", account_name="National Carrier Logistics Ltd",
            account_number="1000234567", currency="USD", opening_balance=Decimal("2000"),
        )
        self.url = reverse("money:bank_account", args=[self.account.pk])

    def record(self, direction, amount, with_cash=False, day=None):
        data = {"day": (day or self.today).isoformat(), "direction": direction, "amount": amount, "description": "Test"}
        if with_cash:
            data["with_cash"] = "on"
        return self.client.post(self.url, data)

    def test_balance_is_opening_plus_deposits_minus_withdrawals(self):
        self.client.force_login(self.finance)
        self.record("in", "500")
        self.record("out", "150")
        self.assertEqual(self.account.balance(), Decimal("2350"))

    def test_depositing_office_cash_takes_it_out_of_the_cash_book(self):
        self.add("in", "800", currency="USD")
        self.client.force_login(self.finance)
        self.record("in", "500", with_cash=True)

        self.assertEqual(cash.balance(self.company, "USD", self.today), Decimal("300"))
        linked = BankEntry.objects.get().cash_entry
        self.assertEqual(linked.category, "bank")
        self.assertEqual(linked.direction, CashEntry.OUT)

    def test_office_cash_on_a_closed_day_is_refused(self):
        cash.close_day(self.company, self.yesterday, Decimal("0"), Decimal("0"), self.finance)
        self.client.force_login(self.finance)
        response = self.record("in", "500", with_cash=True, day=self.yesterday)
        self.assertContains(response, "cash book for that day is closed")
        self.assertFalse(BankEntry.objects.exists())

    def test_removing_a_bank_entry_removes_its_cash_entry(self):
        self.client.force_login(self.finance)
        self.record("out", "100", with_cash=True)
        entry = BankEntry.objects.get()
        self.client.post(reverse("money:delete_bank_entry", args=[entry.pk]))
        self.assertFalse(BankEntry.objects.exists())
        self.assertFalse(CashEntry.objects.exists())

    def test_who_can_do_what(self):
        self.client.force_login(self.finance)
        add = self.client.post(reverse("money:bank_accounts"), {
            "bank_name": "KCB", "account_name": "NCL", "account_number": "1", "currency": "SSP", "opening_balance": "0",
        })
        self.assertEqual(add.status_code, 403)

        self.client.force_login(self.officer)
        self.assertEqual(self.client.get(self.url).status_code, 403)

        self.client.force_login(self.other_finance)
        self.assertEqual(self.client.get(self.url).status_code, 404)


class FieldLedgerTests(MoneyTestCase):
    url = reverse_lazy("money:field_ledger")

    def give(self, kind, amount, currency="SSP", day=None, officer=None):
        return self.client.post(self.url, {
            "officer": (officer or self.officer).pk, "kind": kind, "day": (day or self.today).isoformat(),
            "amount": amount, "currency": currency, "description": "Truck UAX 123B",
        })

    def test_giving_money_takes_it_out_of_the_cash_box(self):
        self.add("in", "500000")
        self.client.force_login(self.finance)
        self.give("given", "300000")

        self.assertEqual(field.holding(self.officer)["SSP"], Decimal("300000"))
        self.assertEqual(cash.balance(self.company, "SSP", self.today), Decimal("200000"))

    def test_officer_records_spending_and_hands_back_the_rest(self):
        self.client.force_login(self.finance)
        self.give("given", "300000")

        self.client.force_login(self.officer)
        self.client.post(self.url, {"day": self.today.isoformat(), "amount": "250000", "currency": "SSP", "description": "Border charges"})
        spent = FieldEntry.objects.get(kind="spent")
        self.assertEqual(spent.officer, self.officer)
        self.assertIsNone(spent.cash_entry)

        self.client.force_login(self.finance)
        self.give("returned", "50000")
        self.assertEqual(field.holding(self.officer)["SSP"], Decimal("0"))
        self.assertEqual(cash.balance(self.company, "SSP", self.today), Decimal("-250000"))

    def test_officer_sees_only_their_own_entries(self):
        other_officer = User.objects.create_user(
            email="second@field.test", password=PASSWORD, full_name="Second Officer", company=self.company, role=User.FIELD_OFFICER
        )
        self.client.force_login(self.finance)
        self.give("given", "1000", officer=other_officer)

        self.client.force_login(self.officer)
        page = self.client.get(self.url)
        self.assertNotContains(page, "Truck UAX 123B")
        # An officer cannot give themselves money: the kind and officer are set for them
        self.client.post(self.url, {"officer": self.officer.pk, "kind": "given", "day": self.today.isoformat(),
                                    "amount": "999", "currency": "SSP", "description": "Mine"})
        self.assertEqual(FieldEntry.objects.get(description="Mine").kind, "spent")

    def test_giving_on_a_closed_cash_day_is_refused(self):
        cash.close_day(self.company, self.yesterday, Decimal("0"), Decimal("0"), self.finance)
        self.client.force_login(self.finance)
        response = self.give("given", "100", day=self.yesterday)
        self.assertContains(response, "cash book for that day is closed")
        self.assertFalse(FieldEntry.objects.exists())

    def test_officers_from_another_company_cannot_be_chosen(self):
        stranger = make_user(self.other_company, User.FIELD_OFFICER)
        self.client.force_login(self.finance)
        response = self.give("given", "100", officer=stranger)
        self.assertContains(response, "Select a valid choice")
