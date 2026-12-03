"""
The platform admin screens at /admin/.
This is where we (the people running the platform) approve new companies,
pause or restore access when the monthly fee is late or paid, and approve
name changes. Agency staff never see these pages.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.urls import reverse
from django.utils import timezone

from billing.fees import fee_status, refresh_paid_until, start_fee

from .emails import (
    send_access_paused_email,
    send_access_restored_email,
    send_company_approved_email,
    send_name_change_email,
)
from .models import Company, Invitation, User


# Django's built-in user forms expect a username. These point them at our User instead.
class AdminUserCreateForm(UserCreationForm):
    class Meta:
        model = User
        fields = ["email", "full_name", "company", "role"]


class AdminUserEditForm(UserChangeForm):
    class Meta:
        model = User
        fields = "__all__"


class FeeFilter(admin.SimpleListFilter):
    """Lets the admin list who to pause, who is late and who is due soon."""

    title = "monthly fee"
    parameter_name = "fee"

    def lookups(self, request, model_admin):
        return [
            ("pause_now", "Late, ready to pause"),
            ("late", "Late, within grace days"),
            ("due_soon", "Due within 7 days"),
            ("paid", "Paid up"),
            ("free", "Free"),
        ]

    def queryset(self, request, queryset):
        if not self.value():
            return queryset
        wanted = [company.pk for company in queryset if fee_status(company).state == self.value()]
        return queryset.filter(pk__in=wanted)


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ["name", "status", "fee_column", "requested_name", "phone", "created_at"]
    list_filter = ["status", FeeFilter]
    search_fields = ["name", "registration_number", "phone"]
    readonly_fields = ["created_at", "approved_at", "paid_until"]
    actions = ["approve_companies", "suspend_companies", "approve_name_change", "reject_name_change"]

    @admin.display(description="Monthly fee", ordering="paid_until")
    def fee_column(self, company):
        fee = fee_status(company)
        if fee.state == "free":
            return "Free"
        if fee.state == "not_started":
            return "Starts on approval"
        if fee.state == "pause_now":
            return f"{fee.days} days late, pause"
        if fee.state == "late":
            return f"{fee.days} day{'s' if fee.days != 1 else ''} late"
        return f"Paid until {fee.paid_until:%d %b %Y}"

    def save_model(self, request, company, form, change):
        super().save_model(request, company, form, change)
        # The free days or the fee setting may have changed
        refresh_paid_until(company)

    @admin.action(description="Approve, or restore access after payment")
    def approve_companies(self, request, queryset):
        login_link = request.build_absolute_uri(reverse("accounts:login"))
        count = 0
        for company in queryset.exclude(status=Company.APPROVED):
            was_paused = company.status == Company.SUSPENDED
            company.status = Company.APPROVED
            # Keep the first approval date. Restoring access is not a new approval.
            if company.approved_at is None:
                company.approved_at = timezone.now()
            start_fee(company)
            company.save()
            refresh_paid_until(company)

            if was_paused:
                send_access_restored_email(company, login_link)
            else:
                send_company_approved_email(company, login_link)
            count += 1
        self.message_user(request, f"Opened the workspace for {count} company(ies). Their managers were emailed.")

    @admin.action(description="Pause access (for example, fee not paid)")
    def suspend_companies(self, request, queryset):
        count = 0
        for company in queryset.exclude(status=Company.SUSPENDED):
            company.status = Company.SUSPENDED
            company.save()
            send_access_paused_email(company)
            count += 1
        self.message_user(
            request,
            f"Paused access for {count} company(ies). Their staff cannot open the workspace, "
            f"their records stay safe, and their managers were emailed.",
        )

    @admin.action(description="Approve requested name change")
    def approve_name_change(self, request, queryset):
        login_link = request.build_absolute_uri(reverse("accounts:login"))
        for company in queryset.exclude(requested_name=""):
            taken = Company.objects.filter(name__iexact=company.requested_name).exclude(pk=company.pk).exists()
            if taken:
                self.message_user(request, f"{company.requested_name} is already taken. {company.name} was not renamed.", level="error")
                continue
            old_name = company.name
            company.name = company.requested_name
            company.requested_name = ""
            company.save()
            send_name_change_email(company, old_name, login_link)
            self.message_user(request, f"{old_name} is now {company.name}.")

    @admin.action(description="Reject requested name change")
    def reject_name_change(self, request, queryset):
        count = queryset.exclude(requested_name="").update(requested_name="")
        self.message_user(request, f"Rejected {count} name change request(s).")


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    form = AdminUserEditForm
    add_form = AdminUserCreateForm
    ordering = ["email"]
    list_display = ["email", "full_name", "company", "role", "is_active"]
    list_filter = ["role", "is_active", "company"]
    search_fields = ["email", "full_name"]
    fieldsets = [
        (None, {"fields": ["email", "password"]}),
        ("Person", {"fields": ["full_name", "company", "role"]}),
        ("Access", {"fields": ["is_active", "is_staff", "is_superuser"]}),
        ("Dates", {"fields": ["last_login", "date_joined"]}),
    ]
    add_fieldsets = [
        (None, {"fields": ["email", "full_name", "company", "role", "password1", "password2"]}),
    ]


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = ["full_name", "email", "company", "role", "created_at", "expires_at", "accepted_at", "cancelled_at"]
    list_filter = ["company", "role"]
    search_fields = ["full_name", "email"]
    exclude = ["token_hash"]
