"""
Low attendance warning email, sent through Brevo (same secrets as notifier.py).
"""

import html

import requests

from src.utils.notifier import BREVO_URL, _load_brevo_config


def send_low_attendance_email(receiver_email, student_name, subject_name, percent, target):
    """Returns (ok, error_message). error_message is empty on success."""
    config = _load_brevo_config()
    if config is None:
        return False, "Email service is not configured in secrets.toml."

    api_key, sender_email, sender_name = config
    payload = {
        "sender": {"name": sender_name, "email": sender_email},
        "to": [{"email": receiver_email}],
        "subject": f"Low attendance warning: {subject_name}",
        "htmlContent": (
            "<p>Dear Student/Parent,</p>"
            f"<p>The attendance of <b>{html.escape(student_name)}</b> in <b>{html.escape(subject_name)}</b> "
            f"is currently <b>{percent}%</b>, which is below the required <b>{target}%</b>.</p>"
            "<p>Please attend the upcoming classes regularly. If you think this is a mistake, "
            "please contact the teacher.</p>"
            f"<p>Regards,<br>{html.escape(sender_name)}</p>"
        ),
    }
    headers = {"accept": "application/json", "api-key": api_key, "content-type": "application/json"}
    try:
        response = requests.post(BREVO_URL, json=payload, headers=headers, timeout=10)
    except Exception as e:
        return False, str(e)
    if response.status_code in (200, 201):
        return True, ""
    return False, f"{response.status_code} - {response.text}"
