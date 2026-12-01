"""
Security helpers: login lockout, signed enrollment tokens, biometric encryption,
session timeout and a simple device fingerprint.

Password and PIN hashing stays in src/database/db.py (bcrypt).

Required secrets (.streamlit/secrets.toml):
    [security]
    token_key = "long random string"        # signs QR enrollment tokens
    encryption_key = "urlsafe base64 key"   # Fernet key for biometric data
    idle_minutes = 30                       # optional, session timeout
"""

import base64
import hashlib
import hmac
import json
import secrets as pysecrets
import time

import numpy as np
import streamlit as st

MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 10
DEFAULT_IDLE_MINUTES = 30


def _cfg(name, default=None):
    try:
        return st.secrets["security"][name]
    except Exception:
        return default


# ---------------------------------------------------------------- lockout
def lock_state(locked_until):
    """Returns (is_locked, seconds_left). locked_until is epoch seconds or None."""
    if locked_until and float(locked_until) > time.time():
        return True, int(float(locked_until) - time.time())
    return False, 0


def next_failure_state(failed_attempts):
    """Returns (new_attempt_count, locked_until_or_None) after one more failed login."""
    count = int(failed_attempts or 0) + 1
    if count >= MAX_FAILED_ATTEMPTS:
        return 0, time.time() + LOCK_MINUTES * 60
    return count, None


def lock_message(seconds_left):
    minutes = max(1, (seconds_left + 59) // 60)
    return f"Too many wrong attempts. Try again in about {minutes} minute(s)."


# ---------------------------------------------------------------- signed tokens
def _token_key():
    key = _cfg("token_key")
    if not key:
        raise RuntimeError("Missing [security] token_key in secrets.toml")
    return key.encode("utf-8")


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def new_nonce():
    return pysecrets.token_hex(8)


def make_enroll_token(subject_id, teacher_id, nonce, ttl_hours=24):
    """Signed, expiring token that goes inside the QR code."""
    payload = {
        "s": subject_id,
        "t": teacher_id,
        "n": nonce,
        "e": int(time.time() + ttl_hours * 3600),
    }
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(_token_key(), body.encode(), hashlib.sha256).digest())
    return f"AN1.{body}.{sig}"


def read_enroll_token(token):
    """Returns (payload, error). Exactly one of them is None."""
    try:
        version, body, sig = token.strip().split(".")
    except Exception:
        return None, "This is not an AttendNova enrollment code."
    if version != "AN1":
        return None, "This is not an AttendNova enrollment code."
    expected = _b64(hmac.new(_token_key(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None, "This enrollment code is not valid."
    try:
        payload = json.loads(_unb64(body))
    except Exception:
        return None, "This enrollment code is damaged."
    if payload.get("e", 0) < time.time():
        return None, "This enrollment code has expired. Ask your teacher for a new one."
    return payload, None


# ---------------------------------------------------------------- biometric encryption
def _fernet():
    from cryptography.fernet import Fernet

    key = _cfg("encryption_key")
    if not key:
        return None
    return Fernet(key.encode("utf-8"))


def encode_embedding(vector):
    """
    Returns the value to store for a face or voice embedding.
    Encrypted text when an encryption key is configured, otherwise a plain list.
    """
    if vector is None:
        return None
    values = [float(x) for x in np.asarray(vector).ravel()]
    fernet = _fernet()
    if fernet is None:
        return values
    return "enc1:" + fernet.encrypt(json.dumps(values).encode()).decode()


def decode_embedding(stored):
    """Reads an embedding in any stored form (encrypted, JSON text or list). Returns a list or None."""
    if stored is None or stored == "":
        return None
    if isinstance(stored, str):
        if stored.startswith("enc1:"):
            fernet = _fernet()
            if fernet is None:
                return None
            return json.loads(fernet.decrypt(stored[5:].encode()))
        return json.loads(stored)
    return [float(x) for x in stored]


# ---------------------------------------------------------------- session timeout
def idle_limit_seconds(role):
    minutes = float(_cfg("idle_minutes", DEFAULT_IDLE_MINUTES))
    if role == "admin":
        minutes = min(minutes, 15)
    return minutes * 60


def session_expired(role, state=None):
    """
    Call once per rerun while logged in. Returns True (and the caller should log out)
    when the user has been idle for too long; otherwise refreshes the activity time.
    """
    state = st.session_state if state is None else state
    key = f"last_active_{role}"
    now = time.time()
    last = state.get(key)
    state[key] = now
    return bool(last and now - last > idle_limit_seconds(role))


# ---------------------------------------------------------------- device fingerprint
def device_id():
    """
    Stable id for this browser session, kept in session state. It is not a hard
    identity: it only helps spot many different students using one browser.
    """
    if "device_id" not in st.session_state:
        st.session_state["device_id"] = pysecrets.token_hex(8)
    return st.session_state["device_id"]


def client_ip():
    """Best-effort client IP from request headers (None when not available)."""
    try:
        headers = st.context.headers
        forwarded = headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return headers.get("X-Real-Ip")
    except Exception:
        return None
