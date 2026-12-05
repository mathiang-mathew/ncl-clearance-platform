"""
Where the platform admin records fee payments at /admin/billing/payment/.
The list shows the total of whatever is listed, so picking a month at the top
gives that month's income.
"""

from django.contrib import admin
from django.db.models import Sum

from accounts.admin_titles import PlainListTitle
from accounts.emails import long_date, send_payment_receipt_email

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(PlainListTitle, admin.ModelAdmin):
    list_display = ["receipt_number", "company", "paid_on", "amount_display", "months", "method", "reference", "recorded_by"]
    list_filter = ["method", "currency"]
    search_fields = ["company__name", "reference"]
    date_hierarchy = "paid_on"
    autocomplete_fields = ["company"]
    fields = ["company", "paid_on", "amount", "currency", "months", "method", "reference", "note"]

    @admin.display(description="Receipt", ordering="pk")
    def receipt_number(self, payment):
        return payment.receipt_number

    @admin.display(description="Amount", ordering="amount")
    def amount_display(self, payment):
        return payment.amount_display

    def get_form(self, request, payment=None, **kwargs):
        form = super().get_form(request, payment, **kwargs)
        # A payment form is not the place to add or edit companies, so hide those small buttons
        if "company" in form.base_fields:
            widget = form.base_fields["company"].widget
            widget.can_add_related = False
            widget.can_change_related = False
            widget.can_delete_related = False
            widget.can_view_related = False
        return form

    def get_readonly_fields(self, request, payment=None):
        # Once saved, a payment stays with its agency. Delete it and add a new one if it was wrong.
        return ["company"] if payment else []

    def save_model(self, request, payment, form, change):
        is_new = payment.pk is None
        if is_new:
            payment.recorded_by = request.user
        super().save_model(request, payment, form, change)

        if is_new:
            company = payment.company
            company.refresh_from_db()
            send_payment_receipt_email(payment)
            note = f"{company} is now paid until {long_date(company.paid_until)}. Its managers were emailed a receipt."
            if company.status == company.SUSPENDED:
                note += " Its access is still paused. Restore it from Companies."
            self.message_user(request, note)

    def changelist_view(self, request, extra_context=None):
        response = super().changelist_view(request, extra_context)
        try:
            listed = response.context_data["cl"].queryset
        except (AttributeError, KeyError):
            # A redirect or an error page, nothing to add up
            return response
        response.context_data["totals"] = (
            listed.values("currency").annotate(total=Sum("amount")).order_by("currency")
        )
        return response
