from datetime import timedelta

from django import forms
from django.db.models import Q
from django.utils import timezone

from accounts.models import User

from .models import BankAccount, BankEntry, CashEntry, FieldEntry

MONEY = {"min_value": 0, "max_digits": 14, "decimal_places": 2}


class CashEntryForm(forms.ModelForm):
    class Meta:
        model = CashEntry
        fields = ["direction", "amount", "currency", "category", "description"]
        labels = {"direction": "In or out", "category": "What kind"}
        help_texts = {"description": "For example: Kenyi Traders paid for truck UAX 123B."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The automatic kinds are added by the platform, not typed in
        self.fields["direction"].choices = [("", "Choose in or out")] + CashEntry.DIRECTION_CHOICES
        self.fields["category"].choices = [
            choice for choice in CashEntry.CATEGORY_CHOICES if choice[0] not in CashEntry.AUTOMATIC_CATEGORIES
        ]


class BankAccountForm(forms.ModelForm):
    class Meta:
        model = BankAccount
        fields = ["bank_name", "account_name", "account_number", "currency", "opening_balance"]


class BankEntryForm(forms.ModelForm):
    with_cash = forms.BooleanField(
        label="This is office cash",
        required=False,
        help_text="Tick it for cash carried from the office to the bank, or taken out of the bank for the office. "
                  "The cash book is updated too.",
    )

    class Meta:
        model = BankEntry
        fields = ["day", "direction", "amount", "description", "reference"]
        labels = {"direction": "Deposit or withdrawal"}
        widgets = {"day": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["direction"].choices = [("", "Choose one")] + BankEntry.DIRECTION_CHOICES

    def clean_day(self):
        return not_in_future(self.cleaned_data["day"])


def recent_operations(company):
    """Operations a field officer might be paying for: still in progress, or from the last 60 days."""
    from book.models import Operation

    since = timezone.localdate() - timedelta(days=60)
    return company.operations.filter(Q(status=Operation.IN_PROGRESS) | Q(day__gte=since)).order_by("-day", "-number")


def operation_field(field, company):
    field.queryset = recent_operations(company)
    field.label_from_instance = lambda operation: f"{operation.truck_number}, {operation.reference}"
    field.empty_label = "Not for one truck"


class FieldEntryForm(forms.ModelForm):
    """For managers and finance officers: give money, take it back, or note spending for an officer."""

    class Meta:
        model = FieldEntry
        fields = ["officer", "kind", "day", "amount", "currency", "description", "operation"]
        labels = {"kind": "What happened"}
        widgets = {"day": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}
        help_texts = {"description": "For example: Border charges for truck UAX 123B."}

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["officer"].queryset = company.users.filter(role=User.FIELD_OFFICER, is_active=True).order_by("full_name")
        self.fields["officer"].label_from_instance = lambda person: person.full_name
        self.fields["officer"].empty_label = "Choose an officer"
        self.fields["kind"].choices = [("", "Choose one")] + FieldEntry.KIND_CHOICES
        operation_field(self.fields["operation"], company)

    def clean_day(self):
        return not_in_future(self.cleaned_data["day"])


class SpentForm(forms.ModelForm):
    """For field officers: what they spent at the border."""

    class Meta:
        model = FieldEntry
        fields = ["day", "amount", "currency", "description", "operation"]
        labels = {"description": "What it was for"}
        widgets = {"day": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}
        help_texts = {"description": "For example: Border charges for truck UAX 123B."}

    def __init__(self, *args, company, **kwargs):
        super().__init__(*args, **kwargs)
        operation_field(self.fields["operation"], company)

    def clean_day(self):
        return not_in_future(self.cleaned_data["day"])


def not_in_future(day):
    if day > timezone.localdate():
        raise forms.ValidationError("The day cannot be in the future.")
    return day


class CloseDayForm(forms.Form):
    counted_ssp = forms.DecimalField(label="SSP in the box", **MONEY)
    counted_usd = forms.DecimalField(label="USD in the box", **MONEY)
    note = forms.CharField(max_length=200, required=False)
