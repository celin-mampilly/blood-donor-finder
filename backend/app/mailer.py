
"""Central email service using Brevo Transactional Email API."""

import json
import logging
from html import escape
from typing import Optional
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from .config import settings

log = logging.getLogger(__name__)


def email_configured() -> bool:
    """Check whether Brevo API credentials are configured."""
    return bool(settings.brevo_api_key and settings.mail_from)


def send_email(
    to: str,
    subject: str,
    text: str,
    html: Optional[str] = None,
    reply_to: Optional[str] = None,
) -> bool:
    """Send one transactional email through Brevo."""

    if not email_configured():
        log.error(
            "Brevo is not configured. Check BREVO_API_KEY and MAIL_FROM."
        )
        return False

    payload = {
        "sender": {
            "name": "Blood Donor Finder",
            "email": settings.mail_from,
        },
        "to": [{"email": to}],
        "subject": subject,
        "textContent": text,
    }

    if html:
        payload["htmlContent"] = html

    if reply_to:
        payload["replyTo"] = {"email": reply_to}

    request = Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "api-key": settings.brevo_api_key,
            "content-type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))

            log.info(
                "Brevo accepted email to %s. Message ID: %s",
                to,
                result.get("messageId"),
            )
            return True

    except HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        log.error(
            "Brevo API returned HTTP %s: %s",
            exc.code,
            error_body,
        )
        return False

    except (URLError, TimeoutError, OSError):
        log.exception("Could not connect to Brevo API.")
        return False

    except Exception:
        log.exception("Unexpected error while sending email to %s", to)
        return False


def send_password_reset(to: str, name: str, link: str) -> bool:
    minutes = settings.reset_token_expire_minutes

    text = (
        f"Hi {name},\n\n"
        "We received a request to reset your Blood Donor Finder password.\n"
        f"Open this link to choose a new one (it expires in {minutes} minutes):\n\n"
        f"{link}\n\n"
        "If you did not ask for this, you can ignore this email. "
        "Your password will not change."
    )

    html = (
        f"<p>Hi {escape(name)},</p>"
        "<p>We received a request to reset your Blood Donor Finder password.</p>"
        f'<p><a href="{escape(link, quote=True)}" '
        'style="display:inline-block;padding:10px 18px;background:#b91c1c;'
        'color:#fff;border-radius:8px;text-decoration:none;font-weight:600">'
        "Reset my password</a></p>"
        f"<p>This link expires in {minutes} minutes. "
        "If you did not ask for this, you can ignore this email.</p>"
    )

    return send_email(
        to,
        "Reset your Blood Donor Finder password",
        text,
        html,
    )


def send_support_message(
    ticket_id: int,
    name: str,
    email: str,
    role: str,
    category: str,
    subject: str,
    message: str,
    is_reply: bool = False,
) -> bool:
    """Notify the support inbox about a new message."""

    to = settings.support_email or settings.mail_from
    kind = "New reply" if is_reply else "New support message"
    link = f"{settings.frontend_url.rstrip('/')}/admin/support"

    text = (
        f"{kind} (ticket #{ticket_id})\n\n"
        f"From: {name} ({role})\n"
        f"Email: {email}\n"
        f"Category: {category}\n"
        f"Subject: {subject}\n\n"
        f"{message}\n\n"
        f"Reply in the admin page:\n{link}\n"
    )

    return send_email(
        to,
        f"[Support] {category}: {subject}",
        text,
        reply_to=email,
    )


def send_support_reply(
    to: str, name: str, subject: str, reply: str, link: str
) -> bool:
    text = (
        f"Hi {name},\n\n"
        f"Our team replied to your message \"{subject}\":\n\n"
        f"{reply}\n\n"
        f"Read the conversation and answer here:\n{link}\n"
    )
    return send_email(to, f"Re: {subject}", text)


def send_support_resolved(
    to: str, name: str, subject: str, link: str
) -> bool:
    text = (
        f"Hi {name},\n\n"
        f"We've marked your message \"{subject}\" as resolved.\n"
        f"If you still need help, just reply here:\n{link}\n"
    )
    return send_email(to, f"Resolved: {subject}", text)


def send_slot_open(
    to: str, name: str, hospital: str, blood_group: str, link: str
) -> bool:
    text = (
        f"Hi {name},\n\n"
        f"A slot just opened for a {blood_group} blood request "
        f"from {hospital}.\n"
        f"Accept here if you can help:\n{link}\n"
    )
    return send_email(
        to,
        f"A slot opened: {blood_group} blood needed at {hospital}",
        text,
    )


def send_camp_announcement(
    to: str,
    name: str,
    hospital: str,
    title: str,
    venue: str,
    when: str,
    link: str,
) -> bool:
    text = (
        f"Hi {name},\n\n"
        f"{hospital} is holding a blood donation camp near you:\n\n"
        f"{title}\nWhen: {when}\nWhere: {venue}\n\n"
        f"Book your slot here:\n{link}\n"
    )
    return send_email(to, f"Blood camp near you: {title}", text)


def send_camp_slot_open(
    to: str,
    name: str,
    hospital: str,
    title: str,
    when: str,
    link: str,
) -> bool:
    text = (
        f"Hi {name},\n\n"
        f"A slot just opened at the blood camp "
        f"\"{title}\" ({hospital}, {when}).\n"
        f"Book here:\n{link}\n"
    )
    return send_email(to, f"A slot opened: {title}", text)


def send_camp_cancelled(
    to: str, name: str, hospital: str, title: str, when: str
) -> bool:
    text = (
        f"Hi {name},\n\n"
        f"We're sorry: {hospital} has cancelled the blood camp "
        f"\"{title}\" ({when}).\n"
        "Your booking has been released. Thank you for offering to help.\n"
    )
    return send_email(to, f"Camp cancelled: {title}", text)


def send_request_alert(
    to: str,
    name: str,
    hospital_name: str,
    blood_group: str,
    units: int,
    city: str,
    urgency: str,
    needed_by: str,
    link: str,
    accept_link: Optional[str] = None,
    decline_link: Optional[str] = None,
    reminder: bool = False,
) -> bool:
    """Notify matching donors about a blood request."""

    units_text = f"{units} unit" + ("" if units == 1 else "s")
    place = " ".join(str(city).split())
    one_click = bool(accept_link and decline_link)

    if urgency in ("Urgent", "Critical"):
        subject = f"{urgency}: {blood_group} blood needed in {place}"
    else:
        subject = f"{blood_group} blood needed in {place}"

    if reminder:
        subject = "Reminder: " + subject

    text = (
        f"Hi {name},\n\n"
        f"{'Reminder: this request is still waiting for donors.\n\n' if reminder else ''}"
        f"{hospital_name} in {place} needs {units_text} of "
        f"{blood_group} blood (urgency: {urgency}).\n"
        f"Needed by: {needed_by}\n\n"
        "You are receiving this because your blood group and city "
        "match this request.\n\n"
    )

    if one_click:
        text += (
            "Can you help? Confirm on the next page.\n"
            f"Accept: {accept_link}\n"
            f"Decline: {decline_link}\n\n"
            "These links are personal to you. Please do not forward them.\n"
            f"Or log in to see all your requests: {link}\n\n"
        )
    else:
        text += f"Log in to accept or decline:\n{link}\n\n"

    text += (
        "Please accept only if you are able to donate. "
        "The hospital's medical team confirms your eligibility "
        "before any donation."
    )

    if one_click:
        buttons = (
            '<p><a href="' + escape(accept_link, quote=True) + '" '
            'style="display:inline-block;padding:10px 18px;'
            'background:#b91c1c;color:#fff;border-radius:8px;'
            'text-decoration:none;font-weight:600">Accept</a> '
            '<a href="' + escape(decline_link, quote=True) + '" '
            'style="display:inline-block;padding:10px 18px;'
            'border:1px solid #b91c1c;color:#b91c1c;'
            'border-radius:8px;text-decoration:none">Decline</a></p>'
            f'<p><a href="{escape(link, quote=True)}">Log in</a> '
            "to see all your requests.</p>"
        )
    else:
        buttons = (
            f'<p><a href="{escape(link, quote=True)}" '
            'style="display:inline-block;padding:10px 18px;'
            'background:#b91c1c;color:#fff;border-radius:8px;'
            'text-decoration:none;font-weight:600">View request</a></p>'
        )

    html = (
        f"<p>Hi {escape(name)},</p>"
        f"{'<p><strong>Reminder:</strong> this request is still waiting for donors.</p>' if reminder else ''}"
        f"<p><strong>{escape(hospital_name)}</strong> in {escape(place)} needs "
        f"<strong>{escape(units_text)} of {escape(blood_group)}</strong> blood "
        f"(urgency: {escape(urgency)}).</p>"
        f"<p>Needed by: {escape(needed_by)}</p>"
        "<p>You are receiving this because your blood group and city match "
        "this request.</p>"
        f"{buttons}"
        "<p>Please accept only if you are able to donate. "
        "The hospital's medical team confirms your eligibility "
        "before any donation.</p>"
    )

    return send_email(to, subject, text, html)


def send_stock_enquiry(
    to: str,
    asker: str,
    blood_group: str,
    units: int,
    distance_km: float,
    note: Optional[str],
    link: str,
) -> bool:
    units_text = f"{units} unit" + ("" if units == 1 else "s")

    text = (
        f"{asker} ({distance_km} km from you) is asking whether "
        f"you have {units_text} of {blood_group} blood in stock.\n"
    )

    if note:
        text += f"\nNote: {note}\n"

    text += f"\nPlease answer here:\n{link}\n"

    return send_email(to, f"Stock enquiry: {blood_group} blood", text)


def send_stock_reply(
    to: str,
    replier: str,
    blood_group: str,
    status: str,
    units: Optional[int],
    link: str,
) -> bool:
    if status == "Available":
        said = f"has {units} unit{'' if units == 1 else 's'} of {blood_group} available"
        subject = f"{replier} has {blood_group} in stock"
    else:
        said = f"does not have {blood_group} available"
        subject = f"{replier}: no {blood_group} in stock"

    text = (
        f"{replier} {said}.\n\n"
        f"See all answers here:\n{link}\n"
    )

    return send_email(to, subject, text)


def send_admin_alert(subject: str, text: str) -> bool:
    """Email the admin. The alert also appears in the admin Alerts page."""

    to = settings.support_email or settings.mail_from

    if not to:
        log.error("No SUPPORT_EMAIL or MAIL_FROM configured for admin alerts.")
        return False

    link = f"{settings.frontend_url.rstrip('/')}/admin/alerts"

    return send_email(
        to,
        subject,
        f"{text}\n\nOpen the alerts page:\n{link}\n",
    )
