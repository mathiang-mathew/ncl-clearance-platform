"""
Every email the platform sends lives here, so the wording is easy to find and change.
On a laptop these emails print in the terminal instead of being sent.
"""

from django.conf import settings
from django.core.mail import send_mail


def send_invite_email(invite, link):
    company = invite.company.name
    subject = f"You have been invited to join {company} on {settings.PLATFORM_NAME}"
    message = (
        f"Hello {invite.full_name},\n\n"
        f"{company} has added you to {settings.PLATFORM_NAME} as {invite.get_role_display().lower()}.\n\n"
        f"Open this link to set your password and sign in:\n{link}\n\n"
        f"The link works once and stops working after {settings.INVITE_DAYS} days.\n"
        f"If you were not expecting this, you can ignore this email.\n"
    )
    send_mail(subject, message, None, [invite.email])


def send_company_approved_email(company, login_link):
    emails = [user.email for user in company.managers()]
    if not emails:
        return
    subject = f"{company.name} is approved on {settings.PLATFORM_NAME}"
    message = (
        f"Hello,\n\n"
        f"{company.name} has been approved. You can now sign in and invite your staff:\n"
        f"{login_link}\n"
    )
    send_mail(subject, message, None, emails)


def send_access_paused_email(company):
    """Sent when the platform admin pauses an agency, usually because the monthly fee is due."""
    emails = [user.email for user in company.managers()]
    if not emails:
        return
    subject = f"Access to {settings.PLATFORM_NAME} is paused for {company.name}"
    message = (
        f"Hello,\n\n"
        f"Access to {settings.PLATFORM_NAME} has been paused for {company.name}. "
        f"This usually means the monthly fee is due.\n\n"
        f"Your records are safe. Nothing has been deleted, and your staff can use the workspace again "
        f"as soon as access is restored.\n\n"
        f"Please contact {settings.PLATFORM_OWNER} to pay or to ask about this.\n"
    )
    send_mail(subject, message, None, emails)


def send_access_restored_email(company, login_link):
    emails = [user.email for user in company.managers()]
    if not emails:
        return
    subject = f"Access to {settings.PLATFORM_NAME} is restored for {company.name}"
    message = (
        f"Hello,\n\n"
        f"Thank you. {company.name} can use {settings.PLATFORM_NAME} again, "
        f"with all your records as you left them:\n"
        f"{login_link}\n"
    )
    send_mail(subject, message, None, emails)


def send_name_change_email(company, old_name, login_link):
    emails = [user.email for user in company.managers()]
    if not emails:
        return
    subject = f"Your company name is now {company.name}"
    message = (
        f"Hello,\n\n"
        f"Your request to change the registered name from {old_name} to {company.name} has been approved.\n"
        f"{login_link}\n"
    )
    send_mail(subject, message, None, emails)
