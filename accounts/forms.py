from django import forms
from django.conf import settings
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache
from django.core.files.images import get_image_dimensions

from .models import Company, Invitation, User


class SignInForm(AuthenticationForm):
    """Django's own sign in form, with labels that fit our screens."""

    # "username" lets phones and browsers offer the sign in they saved for this site
    username = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "username"}))
    password = forms.CharField(label="Password", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    error_messages = {
        "invalid_login": "That email and password do not match an account. Check them and try again.",
        "inactive": "This account has been switched off by your manager.",
    }

    def clean(self):
        """
        After too many wrong passwords in a row, the email is locked for a few minutes,
        so nobody can guess a password by trying thousands of them.
        """
        email = (self.cleaned_data.get("username") or "").strip().lower()
        key = f"sign-in-tries:{email}"
        if cache.get(key, 0) >= settings.SIGN_IN_TRIES:
            raise forms.ValidationError(
                f"Too many wrong passwords for this email. Wait {settings.SIGN_IN_LOCK_MINUTES} minutes and try again, "
                "or press Forgot your password."
            )
        try:
            cleaned = super().clean()
        except forms.ValidationError:
            cache.set(key, cache.get(key, 0) + 1, settings.SIGN_IN_LOCK_MINUTES * 60)
            raise
        cache.delete(key)
        return cleaned


class PasswordFields(forms.Form):
    """Two password boxes that must match and pass Django's password rules."""

    password1 = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="At least 8 characters. Avoid common words and only numbers.",
    )
    password2 = forms.CharField(
        label="Type the password again",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("password1")
        p2 = cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "The two passwords are different.")
        elif p1:
            try:
                password_validation.validate_password(p1)
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return cleaned


class RegisterCompanyForm(PasswordFields):
    """A new agency signs up. The person filling it in becomes its first manager."""

    company_name = forms.CharField(label="Registered company name", max_length=150)
    registration_number = forms.CharField(label="Registration number", max_length=60, required=False)
    phone = forms.CharField(label="Company phone", max_length=40)
    address = forms.CharField(label="Office address", max_length=200)
    full_name = forms.CharField(label="Your full name", max_length=120)
    email = forms.EmailField(label="Your email", help_text="You will use this to sign in.")

    field_order = [
        "company_name", "registration_number", "phone", "address",
        "full_name", "email", "password1", "password2",
    ]

    def clean_company_name(self):
        name = self.cleaned_data["company_name"].strip()
        if Company.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError("A company with this name is already registered.")
        return name

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email already has an account. Sign in instead.")
        return email


class InviteForm(forms.ModelForm):
    """A manager invites a new staff member."""

    class Meta:
        model = Invitation
        fields = ["full_name", "email", "role"]
        labels = {"full_name": "Full name", "email": "Email", "role": "Role"}

    def __init__(self, *args, company=None, **kwargs):
        self.company = company
        super().__init__(*args, **kwargs)
        self.fields["role"].initial = User.FIELD_OFFICER

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Someone already has an account with this email.")
        for invite in Invitation.objects.filter(company=self.company, email__iexact=email):
            if invite.is_open:
                raise forms.ValidationError("This person already has an invitation waiting. Resend it from the list.")
        return email


class AcceptInviteForm(PasswordFields):
    """The new staff member picks their password."""


class CompanyDetailsForm(forms.ModelForm):
    """Contact details that print on reports. The name changes through a separate request."""

    class Meta:
        model = Company
        fields = ["registration_number", "phone", "address", "email"]
        labels = {
            "registration_number": "Registration number",
            "phone": "Phone",
            "address": "Office address",
            "email": "Contact email",
        }


class LogoForm(forms.ModelForm):
    """Company logo. It shows in the side menu and, later, on printed reports."""

    MAX_BYTES = 1024 * 1024  # 1 MB

    class Meta:
        model = Company
        fields = ["logo"]
        labels = {"logo": "Choose a file"}
        widgets = {"logo": forms.FileInput(attrs={"accept": "image/png,image/jpeg"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["logo"].required = True

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if not logo:
            raise forms.ValidationError("Choose a PNG or JPG file.")

        # Only check new uploads, not the logo already saved
        if hasattr(logo, "content_type"):
            if logo.content_type not in ("image/png", "image/jpeg"):
                raise forms.ValidationError("The logo must be a PNG or JPG file.")
            if logo.size > self.MAX_BYTES:
                raise forms.ValidationError("The logo is bigger than 1 MB. Make it smaller and try again.")
            width, height = get_image_dimensions(logo)
            if not width or width < 64 or height < 64:
                raise forms.ValidationError("The logo is too small. Use at least 64 by 64 pixels.")
            if width > 2000 or height > 2000:
                raise forms.ValidationError("The logo is too large. Keep each side under 2000 pixels.")
        return logo


class NameChangeForm(forms.Form):
    """Ask the platform admin to change the registered company name."""

    requested_name = forms.CharField(label="New registered name", max_length=150)

    def __init__(self, *args, company=None, **kwargs):
        self.company = company
        super().__init__(*args, **kwargs)

    def clean_requested_name(self):
        name = self.cleaned_data["requested_name"].strip()
        if name.lower() == self.company.name.lower():
            raise forms.ValidationError("That is already your registered name.")
        if Company.objects.filter(name__iexact=name).exclude(pk=self.company.pk).exists():
            raise forms.ValidationError("Another company is already registered with this name.")
        return name


class MyAccountForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name"]
        labels = {"full_name": "Full name"}


class StaffRoleForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["role"]
