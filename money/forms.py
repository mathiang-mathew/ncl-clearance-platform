from django import forms
from django.utils import timezone

from .models import BankAccount, BankEntry, CashEntry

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
        day = self.cleaned_data["day"]
        if day > timezone.localdate():
            raise forms.ValidationError("The day cannot be in the future.")
        return day


class CloseDayForm(forms.Form):
    counted_ssp = forms.DecimalField(label="SSP in the box", **MONEY)
    counted_usd = forms.DecimalField(label="USD in the box", **MONEY)
    note = forms.CharField(max_length=200, required=False)
