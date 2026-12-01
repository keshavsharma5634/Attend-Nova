import random

import streamlit as st

from src.utils import mailer

OTP_VALIDITY_SECONDS = 300  # 5 minutes


def generate_otp():
    """Generates a random 6-digit OTP as a string."""
    return str(random.randint(100000, 999999))


def send_otp_email(receiver_email, otp):
    """
    Sends the OTP to receiver_email using Brevo's transactional email API.
    Requires the following in .streamlit/secrets.toml:

        [brevo]
        api_key = "xkeysib-xxxxxxxxxxxxxxxx"
        sender_email = "youraddress@example.com"
        sender_name = "Smart Attendance"

    sender_email MUST be a verified sender in your Brevo account
    (Brevo dashboard -> Senders, Domains & Dedicated IPs -> Senders -> Add a sender,
    then click the confirmation link Brevo emails you).

    Returns True on success, False otherwise (and shows an st.error).
    """
    if not mailer.is_configured():
        st.error("Email service isn't configured yet. Add the [brevo] section to secrets.toml.")
        return False

    body = (
        f"<p>Your OTP for email verification is: <b>{otp}</b></p>"
        f"<p>This code is valid for {OTP_VALIDITY_SECONDS // 60} minutes. "
        "Please do not share it with anyone.</p>"
    )
    ok, error = mailer.send_html(receiver_email, "Your Verification Code", body)
    if not ok:
        st.error(f"Couldn't send OTP email: {error}")
    return ok
