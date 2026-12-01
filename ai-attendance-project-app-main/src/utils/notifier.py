"""
Absence alert emails, sent through Brevo (the same account and secrets
already used for OTP emails in email_otp.py).

Requires in .streamlit/secrets.toml:

    [brevo]
    api_key = "xkeysib-xxxxxxxxxxxxxxxx"
    sender_email = "youraddress@example.com"
    sender_name = "Smart Attendance"

sender_email must be a verified sender in the Brevo account.
"""

import html

import streamlit as st

from src.utils import mailer

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _load_brevo_config():
    """Returns (api_key, sender_email, sender_name) or None if not configured."""
    try:
        cfg = st.secrets["brevo"]
        return (
            cfg["api_key"],
            cfg["sender_email"],
            cfg.get("sender_name", "Smart Attendance"),
        )
    except Exception:
        return None


def send_absence_email(receiver_email, student_name, session_date, subject_name=""):
    """
    Sends one absence alert email.
    Returns (ok, error_message). error_message is "" on success.
    """
    name = mailer.sender_name()
    safe_name = html.escape(student_name)
    safe_date = html.escape(str(session_date))
    class_part = f" in <b>{html.escape(subject_name)}</b>" if subject_name else ""
    body = (
        "<p>Dear Parent/Student,</p>"
        f"<p><b>{safe_name}</b> was marked <b>absent</b> on {safe_date}{class_part}.</p>"
        "<p>If this is a mistake, please contact the teacher.</p>"
        f"<p>Regards,<br>{html.escape(name)}</p>"
    )
    return mailer.send_html(receiver_email, f"Absence Alert: {student_name} - {session_date}", body)


def send_absence_alerts(students, session_date, subject_name=""):
    """
    students: list of dicts, each with at least "name" and "email".
    Students without an email are skipped.

    Returns a dict:
        {
            "sent":    [student names],
            "failed":  [(student name, error message)],
            "skipped": [student names with no email],
        }
    """
    result = {"sent": [], "failed": [], "skipped": []}

    for student in students:
        name = student.get("name", "Unknown")
        email = (student.get("email") or "").strip()

        if not email:
            result["skipped"].append(name)
            continue

        ok, error = send_absence_email(email, name, session_date, subject_name)
        if ok:
            result["sent"].append(name)
        else:
            result["failed"].append((name, error))

    return result
