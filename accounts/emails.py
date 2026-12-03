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


def long_date(day):
    """3 January 2027"""
    return f"{day.day} {day:%B %Y}"


def send_payment_receipt_email(payment):
    company = payment.company
    emails = [user.email for user in company.managers()]
    if not emails:
        return
    subject = f"Receipt {payment.receipt_number} for your {settings.PLATFORM_NAME} fee"
    message = (
        f"Hello,\n\n"
        f"Thank you. We have received {payment.amount_display} from {company.name} "
        f"by {payment.get_method_display().lower()} on {long_date(payment.paid_on)}.\n\n"
        f"Receipt number: {payment.receipt_number}\n"
        f"Months paid for: {payment.months}\n"
        f"Reference: {payment.reference or 'None'}\n"
        f"Paid until: {long_date(company.paid_until)}\n\n"
        f"{settings.PLATFORM_OWNER}\n"
    )
    send_mail(subject, message, None, emails)


def send_fee_due_soon_email(company, how_to_pay):
    emails = [user.email for user in company.managers()]
    if not emails:
        return
    subject = f"Your {settings.PLATFORM_NAME} fee is due on {long_date(company.paid_until)}"
    message = (
        f"Hello,\n\n"
        f"The monthly fee for {company.name} is {settings.MONTHLY_FEE_USD} US dollars "
        f"and is due on {long_date(company.paid_until)}.\n\n"
        f"{how_to_pay}\n\n"
        f"If you have already paid, thank you. You can ignore this email.\n"
    )
    send_mail(subject, message, None, emails)


def send_fee_late_email(company, pause_after, how_to_pay):
    emails = [user.email for user in company.managers()]
    if not emails:
        return
    subject = f"Your {settings.PLATFORM_NAME} fee was due on {long_date(company.paid_until)}"
    message = (
        f"Hello,\n\n"
        f"The monthly fee for {company.name} was due on {long_date(company.paid_until)} "
        f"and we have not received it yet.\n\n"
        f"Please pay by {long_date(pause_after)} to keep using {settings.PLATFORM_NAME}. "
        f"After that date, access may be paused until the fee is paid. Your records stay safe either way.\n\n"
        f"{how_to_pay}\n"
    )
    send_mail(subject, message, None, emails)


def send_request_decision_email(item, what, detail):
    """Tells a staff member that a manager approved or declined their leave or debt request."""
    decision = "approved" if item.status == item.APPROVED else "declined"
    subject = f"Your {what} was {decision}"
    message = (
        f"Hello {item.person.get_short_name()},\n\n"
        f"{item.decided_by.full_name} {decision} your {what} {detail}.\n"
    )
    if item.manager_note:
        message += f"\nNote: {item.manager_note}\n"
    send_mail(subject, message, None, [item.person.email])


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
