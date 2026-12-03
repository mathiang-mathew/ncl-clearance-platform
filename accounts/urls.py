from django.conf import settings
from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views
from .forms import SignInForm

app_name = "accounts"

urlpatterns = [
    # Signing in and out. Django already has safe views for these.
    path(
        "sign-in/",
        auth_views.LoginView.as_view(
            template_name="accounts/sign_in.html",
            authentication_form=SignInForm,
            redirect_authenticated_user=True,
        ),
        name="login",
    ),
    path("sign-out/", auth_views.LogoutView.as_view(), name="logout"),

    # Forgot password
    path(
        "forgot-password/",
        auth_views.PasswordResetView.as_view(
            template_name="accounts/forgot_password.html",
            email_template_name="accounts/emails/reset_password.txt",
            subject_template_name="accounts/emails/reset_password_subject.txt",
            extra_email_context={"platform_name": settings.PLATFORM_NAME},
            success_url=reverse_lazy("accounts:forgot_password_sent"),
        ),
        name="forgot_password",
    ),
    path(
        "forgot-password/sent/",
        auth_views.PasswordResetDoneView.as_view(template_name="accounts/forgot_password_sent.html"),
        name="forgot_password_sent",
    ),
    path(
        "reset-password/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="accounts/reset_password.html",
            success_url=reverse_lazy("accounts:reset_password_done"),
        ),
        name="reset_password",
    ),
    path(
        "reset-password/done/",
        auth_views.PasswordResetCompleteView.as_view(template_name="accounts/reset_password_done.html"),
        name="reset_password_done",
    ),

    # New companies
    path("register/", views.register_company, name="register"),
    path("waiting/", views.waiting, name="waiting"),

    # Staff
    path("staff/", views.staff, name="staff"),
    path("staff/<int:pk>/role/", views.change_role, name="change_role"),
    path("staff/<int:pk>/switch/", views.switch_staff, name="switch_staff"),
    path("invites/<int:pk>/resend/", views.resend_invite, name="resend_invite"),
    path("invites/<int:pk>/cancel/", views.cancel_invite, name="cancel_invite"),
    path("invite/<str:token>/", views.accept_invite, name="accept_invite"),

    # Company and personal settings
    path("company/", views.company_profile, name="company"),
    path("my-account/", views.my_account, name="my_account"),
]
