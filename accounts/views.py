from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from billing.fees import how_to_pay

from .decorators import manager_required
from .emails import send_invite_email
from .forms import (
    AcceptInviteForm,
    CompanyDetailsForm,
    InviteForm,
    LogoForm,
    MyAccountForm,
    NameChangeForm,
    RegisterCompanyForm,
    StaffRoleForm,
)
from .models import Company, Invitation, User, hash_token


# ---------- Signing up ----------

def register_company(request):
    """A new clearing agency signs up and waits for the platform admin to approve it."""
    if request.user.is_authenticated:
        return redirect("workspace:home")

    form = RegisterCompanyForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data

        # Both rows are saved together, or neither is
        with transaction.atomic():
            company = Company.objects.create(
                name=data["company_name"],
                registration_number=data["registration_number"],
                phone=data["phone"],
                address=data["address"],
            )
            user = User.objects.create_user(
                email=data["email"],
                password=data["password1"],
                full_name=data["full_name"],
                company=company,
                role=User.MANAGER,
            )

        login(request, user)
        return redirect("accounts:waiting")

    return render(request, "accounts/register.html", {"form": form})


@login_required
def waiting(request):
    """Shown while a new company waits for approval, or if it was suspended."""
    company = request.user.company
    if company is None:
        return redirect("admin:index")
    if company.is_approved:
        return redirect("workspace:home")
    return render(request, "accounts/waiting.html", {"company": company, "how_to_pay": how_to_pay()})


# ---------- Staff and invitations ----------

def invite_link(request, raw_token):
    return request.build_absolute_uri(reverse("accounts:accept_invite", args=[raw_token]))


@manager_required
def staff(request):
    """The manager's list of staff, with the form to invite someone new."""
    company = request.user.company
    form = InviteForm(request.POST or None, company=company)

    if request.method == "POST" and form.is_valid():
        invite = form.save(commit=False)
        invite.company = company
        invite.invited_by = request.user
        raw_token = invite.new_link_token()
        invite.save()

        link = invite_link(request, raw_token)
        send_invite_email(invite, link)

        # Show the link once on the next page, so the manager can also send it on WhatsApp
        request.session["new_invite_link"] = link
        messages.success(request, f"Invitation sent to {invite.email}.")
        return redirect("accounts:staff")

    people = company.users.order_by("-is_active", "full_name")
    waiting_invites = company.invitations.filter(accepted_at=None, cancelled_at=None)

    return render(request, "accounts/staff.html", {
        "form": form,
        "people": people,
        "invites": waiting_invites,
        "new_invite_link": request.session.pop("new_invite_link", None),
        "role_choices": User.ROLE_CHOICES,
    })


@manager_required
@require_POST
def resend_invite(request, pk):
    """Send a fresh link. The old one stops working."""
    invite = get_object_or_404(
        Invitation, pk=pk, company=request.user.company, accepted_at=None, cancelled_at=None
    )
    raw_token = invite.new_link_token()
    invite.save()

    link = invite_link(request, raw_token)
    send_invite_email(invite, link)

    request.session["new_invite_link"] = link
    messages.success(request, f"A new link was sent to {invite.email}. The old link no longer works.")
    return redirect("accounts:staff")


@manager_required
@require_POST
def cancel_invite(request, pk):
    invite = get_object_or_404(
        Invitation, pk=pk, company=request.user.company, accepted_at=None, cancelled_at=None
    )
    invite.cancelled_at = timezone.now()
    invite.save()
    messages.success(request, f"The invitation for {invite.full_name} is cancelled. Its link no longer works.")
    return redirect("accounts:staff")


@manager_required
@require_POST
def change_role(request, pk):
    person = get_object_or_404(User, pk=pk, company=request.user.company)

    if person == request.user:
        messages.error(request, "You cannot change your own role. Ask another manager to do it.")
        return redirect("accounts:staff")

    form = StaffRoleForm(request.POST, instance=person)
    if form.is_valid():
        form.save()
        messages.success(request, f"{person.full_name} is now {person.get_role_display().lower()}.")
    else:
        messages.error(request, "Choose a role from the list.")
    return redirect("accounts:staff")


@manager_required
@require_POST
def switch_staff(request, pk):
    """Switch a staff account off (they can no longer sign in) or back on."""
    person = get_object_or_404(User, pk=pk, company=request.user.company)

    if person == request.user:
        messages.error(request, "You cannot switch off your own account.")
        return redirect("accounts:staff")

    person.is_active = not person.is_active
    person.save()

    if person.is_active:
        messages.success(request, f"{person.full_name} can sign in again.")
    else:
        messages.success(request, f"{person.full_name} can no longer sign in. Their past work stays in the records.")
    return redirect("accounts:staff")


def accept_invite(request, token):
    """A new staff member opens their link and sets a password."""
    invite = Invitation.objects.select_related("company").filter(token_hash=hash_token(token)).first()

    if invite is None or not invite.is_open:
        return render(request, "accounts/invite_closed.html", {"invite": invite}, status=410)

    if request.user.is_authenticated:
        return render(request, "accounts/invite_closed.html", {"invite": invite, "signed_in": True})

    form = AcceptInviteForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            # Lock the row, so the same link cannot be used twice at the same moment
            invite = Invitation.objects.select_for_update().get(pk=invite.pk)
            if not invite.is_open or User.objects.filter(email__iexact=invite.email).exists():
                return render(request, "accounts/invite_closed.html", {"invite": invite}, status=410)

            user = User.objects.create_user(
                email=invite.email,
                password=form.cleaned_data["password1"],
                full_name=invite.full_name,
                company=invite.company,
                role=invite.role,
            )
            invite.accepted_at = timezone.now()
            invite.save()

        login(request, user)
        messages.success(request, f"Welcome to {invite.company.name}.")
        return redirect("workspace:home")

    return render(request, "accounts/accept_invite.html", {"invite": invite, "form": form})


# ---------- Company profile ----------

@manager_required
def company_profile(request):
    """
    One page with three small forms: contact details, logo, and a name change request.
    A hidden "action" field tells us which form was sent.
    """
    company = request.user.company
    details_form = CompanyDetailsForm(instance=company)
    logo_form = LogoForm(instance=company)
    name_form = NameChangeForm(company=company)

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "details":
            details_form = CompanyDetailsForm(request.POST, instance=company)
            if details_form.is_valid():
                details_form.save()
                messages.success(request, "Company details saved.")
                return redirect("accounts:company")

        elif action == "logo":
            old_logo = company.logo.name
            logo_form = LogoForm(request.POST, request.FILES, instance=company)
            if logo_form.is_valid():
                logo_form.save()
                # Remove the old file so the folder does not fill up
                if old_logo and old_logo != company.logo.name:
                    company.logo.storage.delete(old_logo)
                messages.success(request, "Logo saved.")
                return redirect("accounts:company")

        elif action == "remove_logo":
            if company.logo:
                company.logo.delete(save=True)
                messages.success(request, "Logo removed.")
            return redirect("accounts:company")

        elif action == "name":
            name_form = NameChangeForm(request.POST, company=company)
            if name_form.is_valid():
                company.requested_name = name_form.cleaned_data["requested_name"]
                company.save()
                messages.success(request, "Name change sent for approval. Your current name stays until it is approved.")
                return redirect("accounts:company")

        elif action == "cancel_name":
            company.requested_name = ""
            company.save()
            messages.success(request, "Name change request withdrawn.")
            return redirect("accounts:company")

    return render(request, "accounts/company.html", {
        "company": company,
        "details_form": details_form,
        "logo_form": logo_form,
        "name_form": name_form,
    })


# ---------- My account ----------

@login_required
def my_account(request):
    """Your own name and password. Works for every role."""
    name_form = MyAccountForm(instance=request.user)
    password_form = PasswordChangeForm(request.user)

    if request.method == "POST":
        if request.POST.get("action") == "name":
            name_form = MyAccountForm(request.POST, instance=request.user)
            if name_form.is_valid():
                name_form.save()
                messages.success(request, "Your name is saved.")
                return redirect("accounts:my_account")

        elif request.POST.get("action") == "password":
            password_form = PasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                # Keep this browser signed in after the password changes
                update_session_auth_hash(request, user)
                messages.success(request, "Your password is changed.")
                return redirect("accounts:my_account")

    return render(request, "accounts/my_account.html", {
        "name_form": name_form,
        "password_form": password_form,
    })
