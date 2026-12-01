"""
One place that sends email through Brevo.

Preferred: Brevo SMTP relay. It is not affected by the "Authorized IPs" block for API keys, so it works
from your laptop and from a hosted app whose IP changes, while API-key blocking stays switched on.
Fallback: the Brevo API (needs the calling IP to be authorised in Brevo).

.streamlit/secrets.toml:

    [brevo]
    sender_email = "verified sender address"
    sender_name = "Smart Attendance"
    smtp_login = "login shown on Brevo > SMTP & API > SMTP"      # e.g. 1234ab001@smtp-brevo.com
    smtp_key = "SMTP key value (not the API key)"
    api_key = "xkeysib-..."                                       # only used when smtp_key is missing
"""
import smtplib
from email.message import EmailMessage

import requests
import streamlit as st

SMTP_HOST = "smtp-relay.brevo.com"
SMTP_PORT = 587
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _cfg():
    try:
        return dict(st.secrets["brevo"])
    except Exception:
        return {}


def sender_name():
    return _cfg().get("sender_name", "Smart Attendance")


def is_configured():
    cfg = _cfg()
    return bool(cfg.get("sender_email") and (cfg.get("smtp_key") or cfg.get("api_key")))


def _via_smtp(cfg, to, subject, html_body):
    message = EmailMessage()
    message["From"] = f'{cfg.get("sender_name", "Smart Attendance")} <{cfg["sender_email"]}>'
    message["To"] = to
    message["Subject"] = subject
    message.set_content("Please view this email in an HTML capable mail app.")
    message.add_alternative(html_body, subtype="html")
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
        server.starttls()
        server.login(cfg.get("smtp_login") or cfg["sender_email"], cfg["smtp_key"])
        server.send_message(message)


def _via_api(cfg, to, subject, html_body):
    payload = {
        "sender": {"name": cfg.get("sender_name", "Smart Attendance"), "email": cfg["sender_email"]},
        "to": [{"email": to}],
        "subject": subject,
        "htmlContent": html_body,
    }
    headers = {"accept": "application/json", "api-key": cfg["api_key"], "content-type": "application/json"}
    response = requests.post(BREVO_URL, json=payload, headers=headers, timeout=10)
    if response.status_code not in (200, 201):
        raise RuntimeError(f"{response.status_code} - {response.text}")


def send_html(to, subject, html_body):
    """Returns (ok, error_message). error_message is empty on success."""
    cfg = _cfg()
    if not cfg.get("sender_email") or not (cfg.get("smtp_key") or cfg.get("api_key")):
        return False, "Email service is not configured in secrets.toml."
    try:
        if cfg.get("smtp_key"):
            _via_smtp(cfg, to, subject, html_body)
        else:
            _via_api(cfg, to, subject, html_body)
        return True, ""
    except Exception as exc:
        return False, str(exc)
