from decimal import Decimal

from django import forms
from django.db.models import Q
from django.utils import timezone

from money.models import BankAccount

from .models import CURRENCY_CHOICES, Bond, Charge, Customer, Operation, OperationPayment


def box_value(amount, currency):
    """What an amount box shows: 25000 for SSP rather than 25000.00, since SSP has no cents."""
    if amount is not None and currency == "SSP" and amount == amount.to_integral_value():
        return amount.quantize(Decimal(1))
    return amount


def tidy_truck_number(number):
    """
    "uax123b " and "UAX 123B" should look the same everywhere, so trucks are easy to find.
    Used by the Business Book, Bonds and Documents.
    """
    number = " ".join(number.upper().split())
    if len(number) < 3 or any(not (letter.isalnum() or letter in " -/") for letter in number):
        raise forms.ValidationError("Use 3 to 50 letters, numbers, spaces, hyphens or slashes.")
    return number


class CompanyNameForm(forms.ModelForm):
    """Checks that the name is not already used in this company, ignoring capital letters."""

    duplicate_message = "This name is already on your list."

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        same_name = self._meta.model.objects.filter(company=self.company, name__iexact=name)
        if self.instance.pk:
            same_name = same_name.exclude(pk=self.instance.pk)
        if same_name.exists():
            raise forms.ValidationError(self.duplicate_message)
        return name


class CustomerForm(CompanyNameForm):
    duplicate_message = "A customer with this name is already on your list."

    class Meta:
        model = Customer
        fields = ["name", "phone", "email", "town", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}
        labels = {"name": "Customer name", "town": "Town"}
        help_texts = {"town": "Or country, if they are outside South Sudan."}


class ChargeForm(forms.ModelForm):
    class Meta:
        model = Charge
        fields = ["name", "currency", "kind", "required", "usual_amount", "sort_order", "notes"]
        labels = {"name": "Charge name"}
        help_texts = {"sort_order": "Lower numbers come first on the truck form."}

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company
        # Sensible choices if these are left out
        self.fields["kind"].required = False
        self.fields["sort_order"].required = False
        if self.instance.pk:
            self.initial["usual_amount"] = box_value(self.instance.usual_amount, self.instance.currency)

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())

    def clean_kind(self):
        return self.cleaned_data.get("kind") or Charge.ONCE

    def clean_sort_order(self):
        return self.cleaned_data.get("sort_order") or 0

    def clean_usual_amount(self):
        amount = self.cleaned_data.get("usual_amount")
        if amount is not None and amount < 0:
            raise forms.ValidationError("The amount cannot be below zero.")
        return amount

    def clean(self):
        cleaned = super().clean()
        name, currency = cleaned.get("name"), cleaned.get("currency")
        # The same name can be used once in SSP and once in USD, like E-permit
        if name and currency:
            same = self.company.charges.filter(name__iexact=name, currency=currency)
            if self.instance.pk:
                same = same.exclude(pk=self.instance.pk)
            if same.exists():
                self.add_error("name", f"A charge with this name is already on your {currency} list.")
        if cleaned.get("kind") == Charge.DATED:
            cleaned["required"] = False
        return cleaned


class OperationForm(forms.ModelForm):
    """
    Add or edit an operation in the Business Book, like the NimOps form:
    the details, then one box for each "once per truck" charge.
    """

    new_customer = forms.CharField(
        label="Or a new consignee",
        max_length=150,
        required=False,
        help_text="Type a name here if the consignee is not on your customer list yet.",
    )

    class Meta:
        model = Operation
        fields = ["day", "truck_number", "container_number", "customer", "new_customer", "goods", "facilitator", "comment", "status"]
        widgets = {"day": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}
        help_texts = {"truck_number": "3 to 50 letters, numbers, spaces, hyphens or slashes. For example: UAX 123B."}

    def __init__(self, *args, company, once_charges=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company
        # Active consignees, plus this truck's own even if it was switched off since,
        # so saving the form never drops it by accident
        self.fields["customer"].queryset = company.customers.filter(
            Q(is_active=True) | Q(pk=self.instance.customer_id)
        ).order_by("name")
        self.fields["customer"].empty_label = "Choose a consignee"

        # One box per "once per truck" charge, filled with what the operation already has.
        # The grid passes the charge list in, so it is not read again for every row.
        if once_charges is None:
            once_charges = list(company.charges.filter(is_active=True, kind=Charge.ONCE))
        self.once_charges = once_charges
        saved = {}
        if self.instance.pk:
            once_ids = {charge.pk for charge in once_charges}
            saved = {row.charge_id: row.amount for row in self.instance.charges.all() if row.charge_id in once_ids}
        for charge in self.once_charges:
            self.fields[self.charge_field(charge)] = forms.DecimalField(
                label=charge.name,
                max_digits=14,
                decimal_places=2,
                required=False,
                initial=box_value(saved.get(charge.pk), charge.currency),
                # data-required lets the page count the needed boxes that are still empty
                widget=forms.NumberInput(attrs={"step": "any", "data-required": "1" if charge.required else "0"}),
            )

    @staticmethod
    def charge_field(charge):
        return f"charge_{charge.pk}"

    def charge_groups(self):
        """The charge boxes per currency, for showing them in two sections."""
        groups = {}
        for charge in self.once_charges:
            groups.setdefault(charge.currency, []).append((charge, self[self.charge_field(charge)]))
        return groups

    def clean_truck_number(self):
        return tidy_truck_number(self.cleaned_data["truck_number"])

    def clean_container_number(self):
        return " ".join(self.cleaned_data["container_number"].upper().split())

    def clean(self):
        cleaned = super().clean()
        new_name = " ".join(cleaned.get("new_customer", "").split())
        if cleaned.get("customer") and new_name:
            self.add_error("new_customer", "Choose a consignee from the list or type a new one, not both.")
        cleaned["new_customer"] = new_name
        return cleaned

    def charge_values(self):
        return {charge: self.cleaned_data.get(self.charge_field(charge)) for charge in self.once_charges}

    def save(self, commit=True):
        operation = super().save(commit=False)
        new_name = self.cleaned_data["new_customer"]
        if new_name:
            # Use the existing customer if the name is already on the list
            operation.customer = (
                self.company.customers.filter(name__iexact=new_name).first()
                or Customer.objects.create(company=self.company, name=new_name)
            )
        if commit:
            operation.save()
        return operation


class DatedEntryForm(forms.Form):
    """A dated entry on an operation, like an E-permit, an agent fee or an adjustment."""

    charge = forms.ModelChoiceField(queryset=Charge.objects.none(), label="What")
    day = forms.DateField(label="Date", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    amount = forms.DecimalField(
        max_digits=14,
        decimal_places=2,
        help_text="Put a minus in front for an adjustment that lowers the total, like -5000.",
    )
    remarks = forms.CharField(max_length=200, required=False)

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["charge"].queryset = company.charges.filter(is_active=True, kind=Charge.DATED)
        self.fields["charge"].label_from_instance = lambda charge: f"{charge.name} ({charge.currency})"
        self.fields["charge"].empty_label = "Choose one"

    def clean_day(self):
        day = self.cleaned_data["day"]
        if day > timezone.localdate():
            raise forms.ValidationError("The date cannot be in the future.")
        return day


class OperationPaymentForm(forms.ModelForm):
    bank_account = forms.ModelChoiceField(queryset=BankAccount.objects.none(), required=False)

    class Meta:
        model = OperationPayment
        fields = ["paid_on", "amount", "currency", "method", "bank_account", "reference"]
        widgets = {"paid_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}
        labels = {"paid_on": "Day paid"}

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["bank_account"].queryset = company.bank_accounts.filter(is_active=True)
        self.fields["bank_account"].empty_label = "Only for bank payments"
        self.fields["currency"].choices = CURRENCY_CHOICES  # SSP first, no empty choice

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("The amount must be more than zero.")
        return amount

    def clean_paid_on(self):
        day = self.cleaned_data["paid_on"]
        if day > timezone.localdate():
            raise forms.ValidationError("The day cannot be in the future.")
        return day

    def clean(self):
        cleaned = super().clean()
        account = cleaned.get("bank_account")
        if cleaned.get("method") == OperationPayment.BANK:
            if not account:
                self.add_error("bank_account", "Choose the bank account it was paid into.")
            elif cleaned.get("currency") and account.currency != cleaned["currency"]:
                self.add_error("bank_account", f"This account holds {account.currency}. Choose an account in {cleaned['currency']}.")
        return cleaned


class BondForm(forms.ModelForm):
    confirm_different = forms.BooleanField(
        label="I checked the other bond for this truck, and this is a different bond.",
        required=False,
    )

    class Meta:
        model = Bond
        fields = ["day", "truck_number", "container_number", "consignee", "goods", "packages", "cvet_declaration", "cuda", "comment"]
        widgets = {"day": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company
        self.asks_to_confirm = False

    def clean_truck_number(self):
        return tidy_truck_number(self.cleaned_data["truck_number"])

    def clean_container_number(self):
        return " ".join(self.cleaned_data["container_number"].upper().split())

    def clean_cvet_declaration(self):
        return self.cleaned_data["cvet_declaration"].strip().upper()

    def clean_cuda(self):
        return self.cleaned_data["cuda"].strip().upper()

    def clean(self):
        cleaned = super().clean()
        others = self.company.bonds.all()
        if self.instance.pk:
            others = others.exclude(pk=self.instance.pk)

        # The same declaration number twice is a mistake, so it is refused
        for field in ("cvet_declaration", "cuda"):
            value = cleaned.get(field)
            if value and others.filter(**{field: value}).exists():
                self.add_error(field, "Another bond already has this number.")

        # Another bond for the same truck may be a repeat, so we ask before saving
        truck = cleaned.get("truck_number")
        if truck and not self.instance.pk and others.filter(truck_number=truck).exists():
            if not cleaned.get("confirm_different"):
                self.asks_to_confirm = True
                self.add_error("confirm_different", f"There is already a bond for {truck}. Check it, then tick this box if this is a different bond.")
        return cleaned
