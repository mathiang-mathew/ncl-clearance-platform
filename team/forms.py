from django import forms

from .models import Announcement, DebtRequest, LeaveRequest


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ["title", "message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 4})}


class LeaveForm(forms.ModelForm):
    class Meta:
        model = LeaveRequest
        fields = ["kind", "starts_on", "ends_on", "reason"]
        widgets = {
            # type="date" gives a date picker on phones and laptops
            "starts_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "ends_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "reason": forms.Textarea(attrs={"rows": 3}),
        }

    def clean(self):
        cleaned = super().clean()
        starts_on = cleaned.get("starts_on")
        ends_on = cleaned.get("ends_on")
        if starts_on and ends_on and ends_on < starts_on:
            self.add_error("ends_on", "The last day cannot be before the first day.")
        return cleaned


class DebtForm(forms.ModelForm):
    class Meta:
        model = DebtRequest
        fields = ["amount", "currency", "reason", "repay_plan"]
        widgets = {"reason": forms.Textarea(attrs={"rows": 3})}
        help_texts = {"repay_plan": "For example: from my salary over the next 3 months."}
