"""
Leave-related emails, sent through the same Brevo account used by
notifier.py and email_otp.py (no new secrets needed).
"""

import base64
import html

import requests

from src.utils.notifier import BREVO_URL, _load_brevo_config


def _send_brevo_email(to_email, subject, html_content, attachments=None):
    """
    Sends one email. attachments is an optional list of
    (filename, bytes) tuples. Returns (ok, error_message).
    """
    config = _load_brevo_config()
    if config is None:
        return False, "Email service is not configured in secrets.toml."

    api_key, sender_email, sender_name = config
    payload = {
        "sender": {"name": sender_name, "email": sender_email},
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html_content,
    }
    if attachments:
        payload["attachment"] = [
            {"name": filename, "content": base64.b64encode(data).decode()}
            for filename, data in attachments
        ]

    headers = {
        "accept": "application/json",
        "api-key": api_key,
        "content-type": "application/json",
    }

    try:
        response = requests.post(BREVO_URL, json=payload, headers=headers, timeout=15)
    except Exception as e:
        return False, str(e)

    if response.status_code in (200, 201):
        return True, ""
    return False, f"{response.status_code} - {response.text}"


def send_new_leave_request_email(teacher_email, teacher_name, student_name,
                                 subject_name, start_date, end_date):
    """
    Tells a teacher that a new leave application is waiting.
    The reason and proof are intentionally NOT included in the email;
    the teacher reads them inside the app.
    """
    if not teacher_email:
        return False, "Teacher has no email on file."

    period = str(start_date) if str(start_date) == str(end_date) else f"{start_date} to {end_date}"
    content = (
        f"<p>Dear {html.escape(teacher_name or 'Teacher')},</p>"
        f"<p><b>{html.escape(student_name)}</b> has submitted a leave application "
        f"for <b>{html.escape(subject_name)}</b> ({html.escape(period)}).</p>"
        "<p>Please open your teacher dashboard and review it in the "
        "<b>Leave Requests</b> tab.</p>"
        "<p>Regards,<br>Smart Attendance</p>"
    )
    return _send_brevo_email(
        teacher_email,
        f"New leave request from {student_name}",
        content,
    )


def send_leave_decision_email(student_email, student_name, subject_name, teacher_name,
                              granted, start_date, end_date, note, stamped_pdf_bytes):
    """
    Tells a student the teacher's decision and attaches the stamped PDF.
    start_date / end_date are the dates actually approved (ignored if rejected).
    """
    if not student_email:
        return False, "Student has no email on file."

    period = str(start_date) if str(start_date) == str(end_date) else f"{start_date} to {end_date}"
    safe_subject = html.escape(subject_name or "your subject")
    safe_teacher = html.escape(teacher_name or "your teacher")

    if granted:
        headline = "Your leave has been approved"
        detail = (
            f"<p>{safe_teacher} approved your leave for <b>{safe_subject}</b> "
            f"for <b>{html.escape(period)}</b>.</p>"
            "<p>Your attendance will be marked as <b>On leave</b> for these dates "
            "automatically.</p>"
        )
    else:
        headline = "Your leave request was not approved"
        detail = (
            f"<p>{safe_teacher} did not approve your leave request for "
            f"<b>{safe_subject}</b>.</p>"
        )

    note_html = f"<p><b>Teacher's note:</b> {html.escape(note)}</p>" if note else ""
    content = (
        f"<p>Dear {html.escape(student_name)},</p>"
        f"<p><b>{headline}.</b></p>"
        f"{detail}{note_html}"
        "<p>The stamped application is attached to this email.</p>"
        "<p>Regards,<br>Smart Attendance</p>"
    )

    attachments = [("leave_application_decision.pdf", stamped_pdf_bytes)] if stamped_pdf_bytes else None
    return _send_brevo_email(student_email, headline, content, attachments)
