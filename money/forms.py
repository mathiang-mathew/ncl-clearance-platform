from django import forms

from .models import CashEntry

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


class CloseDayForm(forms.Form):
    counted_ssp = forms.DecimalField(label="SSP in the box", **MONEY)
    counted_usd = forms.DecimalField(label="USD in the box", **MONEY)
    note = forms.CharField(max_length=200, required=False)
