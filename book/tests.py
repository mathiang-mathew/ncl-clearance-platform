"""
Tests for customers and the charge list. Run them with: python manage.py test
"""

from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Company, User
from money import cash
from money.models import BankAccount, CashEntry

from . import grid
from .models import Bond, Charge, Customer, Operation, OperationPayment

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


class BusinessBookTests(BookTestCase):
    """The Business Book, built to work like NimOps."""

    def setUp(self):
        super().setUp()
        from . import operations

        operations.load_standard_charges(self.company)
        self.ops = operations
        self.today = timezone.localdate()

    def new_operation(self, user=None, **extra):
        """Posts the new operation form. Every needed charge gets 1000 unless extra says otherwise."""
        data = {"day": self.today.isoformat(), "truck_number": "uax 123b", "status": "in_progress", "new_customer": "Kenyi Traders"}
        for charge in self.company.charges.filter(kind=Charge.ONCE):
            data[f"charge_{charge.pk}"] = "1000"
        data.update(extra)
        self.client.force_login(user or self.officer)
        self.client.post(reverse("book:new_operation"), data, follow=True)
        return Operation.objects.latest("pk")

    def test_standard_charges_load_once(self):
        self.assertEqual(self.company.charges.filter(kind=Charge.ONCE, required=True).count(), 16)
        self.assertEqual(self.ops.load_standard_charges(self.company), 0)

    def test_new_operation_gets_a_reference_and_its_charges(self):
        first = self.new_operation()
        second = self.new_operation(truck_number="UBF 902K")

        self.assertEqual(first.reference, f"NCL-{self.today.year}-000001")
        self.assertEqual(second.number, 2)
        self.assertEqual(first.truck_number, "UAX 123B")
        self.assertEqual(first.customer.name, "Kenyi Traders")
        self.assertEqual(second.customer, first.customer)  # the same consignee is not added twice
        self.assertEqual(first.charges.count(), 17)
        self.assertEqual(self.ops.money_rows(first)[0]["charged"], Decimal("17000"))

    def test_record_is_incomplete_until_every_needed_charge_has_a_value(self):
        tariff = self.company.charges.get(name="Tariff")
        operation = self.new_operation(**{f"charge_{tariff.pk}": ""})
        self.assertEqual(self.ops.missing_counts(self.company, [operation])[operation.pk], 1)

        page = self.client.get(reverse("book:operation", args=[operation.pk]))
        self.assertContains(page, "1 needed charge still empty: Tariff")

        # 0 counts as filled in
        data = {"day": self.today.isoformat(), "truck_number": "UAX 123B", "status": "in_progress",
                "customer": operation.customer.pk, f"charge_{tariff.pk}": "0"}
        for charge in self.company.charges.filter(kind=Charge.ONCE).exclude(pk=tariff.pk):
            data[f"charge_{charge.pk}"] = "1000"
        self.client.post(reverse("book:edit_operation", args=[operation.pk]), data)
        self.assertEqual(self.ops.missing_counts(self.company, [operation])[operation.pk], 0)

    def test_dated_entries_can_lower_the_total(self):
        operation = self.new_operation()
        agent_fee = self.company.charges.get(name="Agent Fee")
        adjustment = self.company.charges.get(name="Adjustment")
        url = reverse("book:operation", args=[operation.pk])
        self.client.post(url, {"action": "entry", "charge": agent_fee.pk, "day": self.today.isoformat(), "amount": "50"})
        self.client.post(url, {"action": "entry", "charge": adjustment.pk, "day": self.today.isoformat(),
                               "amount": "-2000", "remarks": "Discount agreed"})
        rows = {row["currency"]: row for row in self.ops.money_rows(operation)}
        self.assertEqual(rows["USD"]["charged"], Decimal("50"))
        self.assertEqual(rows["SSP"]["charged"], Decimal("15000"))

    def test_cash_payment_goes_into_the_cash_book_and_lowers_what_is_owed(self):
        operation = self.new_operation()
        self.client.force_login(self.finance)
        self.client.post(reverse("book:operation", args=[operation.pk]), {
            "action": "payment", "paid_on": self.today.isoformat(), "amount": "10000", "currency": "SSP", "method": "cash",
        })
        payment = OperationPayment.objects.get()
        self.assertEqual(payment.cash_entry.category, "truck")
        self.assertEqual(cash.balance(self.company, "SSP", self.today), Decimal("10000"))
        self.assertEqual(self.ops.money_rows(operation)[0]["owed"], Decimal("7000"))

        # The cash book cannot remove it on its own. The operation page removes both.
        self.assertEqual(self.client.post(reverse("money:delete_cash_entry", args=[payment.cash_entry.pk])).status_code, 403)
        self.client.post(reverse("book:delete_operation_payment", args=[payment.pk]))
        self.assertFalse(CashEntry.objects.exists())

    def test_bank_payment_needs_an_account_in_the_same_currency(self):
        operation = self.new_operation()
        usd_account = BankAccount.objects.create(
            company=self.company, bank_name="Equity Bank", account_name="NCL", account_number="1", currency="USD"
        )
        self.client.force_login(self.finance)
        url = reverse("book:operation", args=[operation.pk])
        response = self.client.post(url, {
            "action": "payment", "paid_on": self.today.isoformat(), "amount": "5000", "currency": "SSP",
            "method": "bank", "bank_account": usd_account.pk,
        })
        self.assertContains(response, "This account holds USD")

        self.client.post(url, {
            "action": "payment", "paid_on": self.today.isoformat(), "amount": "200", "currency": "USD",
            "method": "bank", "bank_account": usd_account.pk, "reference": "EQB-1",
        })
        self.assertEqual(usd_account.balance(), Decimal("200"))
        entry = usd_account.entries.get()
        self.client.post(reverse("money:delete_bank_entry", args=[entry.pk]))
        self.assertTrue(usd_account.entries.exists())  # the bank page sends you to the operation instead

    def test_cash_payment_on_a_closed_day_is_refused(self):
        operation = self.new_operation()
        yesterday = self.today - timedelta(days=1)
        cash.close_day(self.company, yesterday, Decimal("0"), Decimal("0"), self.finance)
        self.client.force_login(self.finance)
        response = self.client.post(reverse("book:operation", args=[operation.pk]), {
            "action": "payment", "paid_on": yesterday.isoformat(), "amount": "100", "currency": "SSP", "method": "cash",
        })
        self.assertContains(response, "cash book for that day is closed")
        self.assertFalse(OperationPayment.objects.exists())

    def test_field_officers_record_operations_but_not_payments(self):
        operation = self.new_operation(user=self.officer)
        response = self.client.post(reverse("book:operation", args=[operation.pk]), {
            "action": "payment", "paid_on": self.today.isoformat(), "amount": "100", "currency": "SSP", "method": "cash",
        })
        self.assertEqual(response.status_code, 403)

    def test_filters_export_and_separate_companies(self):
        self.new_operation(truck_number="UAX 123B")
        self.new_operation(truck_number="KCA 456Z", new_customer="Lado Hardware", status="released")
        book = reverse("book:business_book")

        page = self.client.get(book, {"truck": "uax"})
        self.assertContains(page, "UAX 123B")
        self.assertNotContains(page, "KCA 456Z")
        page = self.client.get(book, {"consignee": "lado", "status": "released", "month": self.today.strftime("%Y-%m")})
        self.assertContains(page, "KCA 456Z")
        self.assertNotContains(page, "UAX 123B")

        export = self.client.get(reverse("book:export_business_book"))
        self.assertIn(f"NCL-{self.today.year}-000001", export.content.decode())

        theirs = self.new_operation(user=self.other_manager, truck_number="SECRET 1")
        self.client.force_login(self.officer)
        self.assertNotContains(self.client.get(book), "SECRET 1")
        self.assertEqual(self.client.get(reverse("book:operation", args=[theirs.pk])).status_code, 404)

    def test_border_spending_shows_on_the_operation(self):
        operation = self.new_operation()
        self.client.post(reverse("money:field_ledger"), {
            "day": self.today.isoformat(), "amount": "3000", "currency": "SSP",
            "description": "Parking at the border", "operation": operation.pk,
        })
        page = self.client.get(reverse("book:operation", args=[operation.pk]))
        self.assertContains(page, "Parking at the border")
        self.assertEqual(self.ops.money_rows(operation)[0]["spent"], Decimal("3000"))


class BondTests(BookTestCase):
    def setUp(self):
        super().setUp()
        self.today = timezone.localdate()
        self.client.force_login(self.officer)

    def save_bond(self, **fields):
        data = {"day": self.today.isoformat(), "truck_number": "uax 123b"}
        data.update(fields)
        return self.client.post(reverse("book:new_bond"), data, follow=True)

    def test_a_bond_is_a_draft_until_every_field_is_filled(self):
        self.save_bond()
        bond = Bond.objects.get()
        self.assertEqual(bond.truck_number, "UAX 123B")
        self.assertFalse(bond.is_complete)

        self.client.post(reverse("book:edit_bond", args=[bond.pk]), {
            "day": self.today.isoformat(), "truck_number": "UAX 123B", "container_number": "MSKU 1",
            "consignee": "Kenyi Traders", "goods": "Rice", "packages": "600", "cvet_declaration": "c-1001", "cuda": "cb-77",
        })
        bond.refresh_from_db()
        self.assertTrue(bond.is_complete)
        self.assertEqual(bond.cvet_declaration, "C-1001")
        self.assertContains(self.client.get(reverse("book:bonds"), {"status": "complete"}), "UAX 123B")
        self.assertNotContains(self.client.get(reverse("book:bonds"), {"status": "draft"}), "UAX 123B")

    def test_the_same_declaration_number_twice_is_refused(self):
        self.save_bond(cvet_declaration="C-1001")
        response = self.save_bond(truck_number="KCA 456Z", cvet_declaration="c-1001")
        self.assertContains(response, "Another bond already has this number")
        self.assertEqual(Bond.objects.count(), 1)

    def test_a_second_bond_for_a_truck_asks_to_confirm(self):
        self.save_bond()
        response = self.save_bond()
        self.assertContains(response, "There is already a bond for UAX 123B")
        self.assertEqual(Bond.objects.count(), 1)

        self.save_bond(confirm_different="on")
        self.assertEqual(Bond.objects.count(), 2)

    def test_bonds_stay_in_their_company_and_only_managers_remove_them(self):
        self.save_bond()
        bond = Bond.objects.get()
        self.assertEqual(self.client.post(reverse("book:delete_bond", args=[bond.pk])).status_code, 403)

        self.client.force_login(self.other_manager)
        self.assertNotContains(self.client.get(reverse("book:bonds")), "UAX 123B")
        self.assertEqual(self.client.get(reverse("book:edit_bond", args=[bond.pk])).status_code, 404)

        self.client.force_login(self.manager)
        self.client.post(reverse("book:delete_bond", args=[bond.pk]))
        self.assertFalse(Bond.objects.exists())


class StatementAndDashboardTests(BookTestCase):
    def setUp(self):
        super().setUp()
        from . import operations

        self.today = timezone.localdate()
        self.kenyi = Customer.objects.create(company=self.company, name="Kenyi Traders")
        tariff = Charge.objects.create(company=self.company, name="Tariff", currency="SSP", required=True)
        for truck, amount in [("UAX 123B", "120000"), ("UBF 902K", "80000")]:
            operation = operations.create(
                Operation(day=self.today, truck_number=truck, customer=self.kenyi), self.company, self.officer
            )
            operations.save_once_charges(operation, {tariff: Decimal(amount)}, self.officer)
        payment = OperationPayment(operation=operation, paid_on=self.today, amount=Decimal("50000"), currency="SSP", method="cash")
        operations.record_payment(payment, self.finance)

    def test_statement_adds_up_every_operation(self):
        self.client.force_login(self.finance)
        page = self.client.get(reverse("book:customer_statement", args=[self.kenyi.pk]))
        self.assertContains(page, "UAX 123B")
        self.assertContains(page, "UBF 902K")
        self.assertEqual(page.context["totals"]["SSP"]["owed"], Decimal("150000"))

        self.client.force_login(self.other_manager)
        self.assertEqual(self.client.get(reverse("book:customer_statement", args=[self.kenyi.pk])).status_code, 404)

    def test_workspace_shows_cash_only_to_people_who_handle_money(self):
        self.client.force_login(self.finance)
        page = self.client.get(reverse("workspace:home"))
        self.assertContains(page, "Cash in the office box")
        self.assertContains(page, '<span class="unit">SSP</span>')
        self.assertEqual(page.context["cash_now"]["SSP"], Decimal("50000"))
        self.assertIn(("in_progress", "In progress", 2), page.context["operation_counts"])

        self.client.force_login(self.officer)
        page = self.client.get(reverse("workspace:home"))
        self.assertNotContains(page, "Cash in the office box")
        self.assertContains(page, '<span class="tag brand">In progress</span>')


class GridTests(BookTestCase):
    """Edit as grid: many operations changed at once."""

    def setUp(self):
        super().setUp()
        from . import operations

        operations.load_standard_charges(self.company)
        self.today = timezone.localdate()
        self.kenyi = Customer.objects.create(company=self.company, name="Kenyi Traders")
        self.first = self.make_operation(1, "UAX 123B")
        self.second = self.make_operation(2, "UBF 902K")
        self.tariff = self.company.charges.get(name="Tariff")
        self.client.force_login(self.officer)

    def make_operation(self, number, truck, company=None):
        company = company or self.company
        return Operation.objects.create(
            company=company, number=number, reference=f"NCL-{self.today.year}-{number:06d}",
            day=self.today, truck_number=truck, customer=self.kenyi if company == self.company else None,
        )

    def row_values(self, operation, **changes):
        """What the grid sends for one row: every box as it is now, with these changes."""
        operation.refresh_from_db()
        p = f"op{operation.pk}"
        values = {
            f"{p}-seen": operation.updated_at.isoformat(),
            f"{p}-day": operation.day.isoformat(),
            f"{p}-truck_number": operation.truck_number,
            f"{p}-container_number": operation.container_number,
            f"{p}-consignee": operation.customer.name if operation.customer else "",
            f"{p}-goods": operation.goods,
            f"{p}-facilitator": operation.facilitator,
            f"{p}-status": operation.status,
            f"{p}-comment": operation.comment,
        }
        amounts = {row.charge_id: row.amount for row in operation.charges.all()}
        for charge in self.company.charges.filter(is_active=True, kind=Charge.ONCE):
            values[f"{p}-charge_{charge.pk}"] = amounts.get(charge.pk, "")
        for name, value in changes.items():
            values[f"{p}-{name}"] = value
        return values

    def save_grid(self, *rows):
        """rows: (operation, values) pairs, like the page sends for the changed rows only."""
        data = {"row": [operation.pk for operation, _ in rows]}
        for _, values in rows:
            data.update(values)
        return self.client.post(reverse("book:grid"), data, follow=True)

    def test_grid_shows_the_filtered_operations_with_a_box_per_charge(self):
        page = self.client.get(reverse("book:grid"), {"truck": "uax"})
        self.assertContains(page, self.first.reference)
        self.assertNotContains(page, self.second.reference)
        self.assertContains(page, f'name="op{self.first.pk}-charge_{self.tariff.pk}"')
        self.assertContains(page, 'value="Kenyi Traders"')

    def test_only_the_sent_rows_are_saved(self):
        response = self.save_grid(
            (self.first, self.row_values(self.first, truck_number="uax 999z", **{f"charge_{self.tariff.pk}": "2500"})),
        )
        self.assertContains(response, "Saved 1 operation.")
        self.first.refresh_from_db()
        self.assertEqual(self.first.truck_number, "UAX 999Z")
        self.assertEqual(self.first.charges.get(charge=self.tariff).amount, Decimal("2500"))
        self.assertFalse(self.second.charges.exists())

    def test_one_wrong_row_means_nothing_is_saved(self):
        response = self.save_grid(
            (self.first, self.row_values(self.first, goods="Cement")),
            (self.second, self.row_values(self.second, truck_number="#")),
        )
        self.assertContains(response, "Nothing was saved yet.")
        self.assertContains(response, "Truck: Use 3 to 50 letters")
        self.first.refresh_from_db()
        self.assertEqual(self.first.goods, "")

    def test_a_truck_changed_by_someone_else_is_not_overwritten(self):
        values = self.row_values(self.first, goods="Cement")
        # Someone saves the truck on its own page while the grid is open
        Operation.objects.filter(pk=self.first.pk).update(updated_at=timezone.now() + timedelta(seconds=5))
        response = self.save_grid((self.first, values))
        self.assertContains(response, "Someone else saved this truck")
        self.first.refresh_from_db()
        self.assertEqual(self.first.goods, "")

    def test_consignee_is_matched_by_name_or_added(self):
        Customer.objects.create(company=self.company, name="Lado Hardware")
        self.save_grid(
            (self.first, self.row_values(self.first, consignee="lado hardware")),
            (self.second, self.row_values(self.second, consignee="Juba Millers")),
        )
        self.first.refresh_from_db()
        self.second.refresh_from_db()
        self.assertEqual(self.first.customer.name, "Lado Hardware")
        self.assertEqual(self.second.customer.name, "Juba Millers")
        self.assertEqual(self.company.customers.count(), 3)

    def test_rows_from_another_company_are_ignored(self):
        theirs = self.make_operation(1, "SSD 111A", company=self.other_company)
        self.save_grid((theirs, self.row_values(theirs, goods="Changed")))
        theirs.refresh_from_db()
        self.assertEqual(theirs.goods, "")

    def test_a_switched_off_consignee_stays_on_the_truck(self):
        self.kenyi.is_active = False
        self.kenyi.save()
        self.save_grid((self.first, self.row_values(self.first, goods="Cement")))
        self.first.refresh_from_db()
        self.assertEqual((self.first.goods, self.first.customer), ("Cement", self.kenyi))

        # The operation's own form keeps it too
        data = {"day": self.today.isoformat(), "truck_number": "UAX 123B", "status": "in_progress", "customer": self.kenyi.pk}
        self.client.post(reverse("book:edit_operation", args=[self.first.pk]), data)
        self.first.refresh_from_db()
        self.assertEqual(self.first.customer, self.kenyi)

    # ---------- Saving one row at a time, as the page's JavaScript does ----------

    def save_row(self, operation, **changes):
        """Sends one row like the page does: plain box names, the operation number and when it was seen."""
        if operation:
            values = {name.split("-", 1)[1]: value for name, value in self.row_values(operation).items()}
            values["operation"] = operation.pk
        else:
            values = {"day": self.today.isoformat(), "status": "in_progress", "operation": ""}
        values.update(changes)
        return self.client.post(reverse("book:grid_save_row"), values, HTTP_X_REQUESTED_WITH="XMLHttpRequest")

    def test_one_row_saves_on_its_own(self):
        response = self.save_row(self.first, truck_number="uax 999z", **{f"charge_{self.tariff.pk}": "2500"})
        answer = response.json()
        self.assertTrue(answer["saved"])
        self.assertEqual(answer["values"]["truck_number"], "UAX 999Z")  # tidied, so the box shows it
        self.first.refresh_from_db()
        self.assertEqual(answer["seen"], self.first.updated_at.isoformat())
        self.assertEqual(self.first.charges.get(charge=self.tariff).amount, Decimal("2500"))

    def test_a_new_row_adds_an_operation_with_its_reference(self):
        answer = self.save_row(None, truck_number="kbz 777x", consignee="Kenyi Traders",
                               **{f"charge_{self.tariff.pk}": "1000"}).json()
        operation = Operation.objects.get(pk=answer["pk"])
        self.assertEqual(answer["reference"], f"NCL-{self.today.year}-000003")
        self.assertEqual((operation.truck_number, operation.customer, operation.created_by), ("KBZ 777X", self.kenyi, self.officer))
        self.assertEqual(operation.charges.get().amount, Decimal("1000"))

    def test_a_wrong_row_says_which_boxes_to_fix(self):
        response = self.save_row(self.first, truck_number="#", day="")
        self.assertEqual(response.status_code, 400)
        answer = response.json()
        self.assertEqual(answer["boxes"], ["day", "truck_number"])
        self.assertIn("Truck: Use 3 to 50 letters, numbers, spaces, hyphens or slashes.", answer["problems"])

    def test_one_row_changed_by_someone_else_is_refused(self):
        Operation.objects.filter(pk=self.first.pk).update(updated_at=timezone.now() + timedelta(seconds=5))
        values = self.row_values(self.first)
        values = {name.split("-", 1)[1]: value for name, value in values.items()}
        values.update({"operation": self.first.pk, "seen": "2020-01-01T00:00:00+00:00", "goods": "Cement"})
        answer = self.client.post(reverse("book:grid_save_row"), values).json()
        self.assertFalse(answer["saved"])
        self.assertIn(grid.CHANGED_BY_SOMEONE_ELSE, answer["problems"])

    def test_another_companys_operation_cannot_be_saved(self):
        theirs = self.make_operation(1, "SSD 111A", company=self.other_company)
        response = self.client.post(reverse("book:grid_save_row"), {"operation": theirs.pk, "truck_number": "SSD 111A"})
        self.assertEqual(response.status_code, 404)

    def test_grid_shows_totals_record_status_and_a_blank_row_to_copy(self):
        self.save_row(self.first, **{f"charge_{self.tariff.pk}": "2500"})
        page = self.client.get(reverse("book:grid"))
        self.assertContains(page, '<span class="money">2,500</span>')  # an SSP total, so no cents
        self.assertContains(page, "15 missing")  # 16 needed charges, Tariff filled in
        self.assertContains(page, "<template data-blank-row>")
