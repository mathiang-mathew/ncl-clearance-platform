from django import forms

from .models import Charge, Customer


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


class ChargeForm(CompanyNameForm):
    duplicate_message = "A charge with this name is already on your list."

    class Meta:
        model = Charge
        fields = ["name", "currency", "usual_amount", "notes"]
        labels = {"name": "Charge name"}

    def clean_usual_amount(self):
        amount = self.cleaned_data.get("usual_amount")
        if amount is not None and amount < 0:
            raise forms.ValidationError("The amount cannot be below zero.")
        return amount
