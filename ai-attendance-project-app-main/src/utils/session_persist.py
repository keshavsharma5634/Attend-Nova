"""
Keeps a user signed in across browser reloads.

After a login a signed, expiring token is stored in a browser cookie, one cookie per role, so an admin, a teacher
and a student can be signed in side by side in different tabs of the same browser. The tab remembers its own role in
the page address (?as=admin), so a reload restores that tab's user only. A page opened without ?as= always shows the
login screen. Logging out removes only that role's cookie.
"""
import hashlib
import hmac
import json
import time

import streamlit as st
import streamlit.components.v1 as components

from src.database.config import supabase
from src.utils.security import _b64, _token_key, _unb64, decode_embedding

COOKIE = "an_session"  # the role is appended: an_session_admin, an_session_teacher, an_session_student
TAB_PARAM = "as"
DATA_KEYS = {"teacher": "teacher_data", "student": "student_data", "admin": "admin_data"}
ID_COLUMNS = {"teacher": ("teachers", "teacher_id"), "student": ("students", "student_id"), "admin": ("admins", "admin_id")}
LIFETIME_HOURS = {"teacher": 12, "student": 12, "admin": 2}


def _sign(body):
    return _b64(hmac.new(_token_key(), body.encode(), hashlib.sha256).digest())


def _make_token(role, user_id):
    payload = {"r": role, "i": user_id, "e": int(time.time() + LIFETIME_HOURS[role] * 3600)}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    return f"AN2.{body}.{_sign(body)}"


def _read_token(token):
    try:
        version, body, sig = token.split(".")
        if version != "AN2" or not hmac.compare_digest(sig, _sign(body)):
            return None
        payload = json.loads(_unb64(body))
        if payload.get("e", 0) < time.time() or payload.get("r") not in DATA_KEYS:
            return None
        return payload
    except Exception:
        return None


def _cookie_script(role, value, max_age):
    # The component iframe shares the origin of the app, so it can write the page cookie.
    components.html(
        f"""<script>
        try {{
          var secure = window.parent.location.protocol === "https:" ? "; Secure" : "";
          window.parent.document.cookie = "{COOKIE}_{role}={value}; path=/; max-age={max_age}; SameSite=Lax" + secure;
        }} catch (e) {{}}
        </script>""",
        height=0,
    )


# The teachers table can hold a large signature image. The session only needs these few columns.
LIGHT_COLUMNS = {"teacher": "teacher_id,name,username,email,mobile_number"}


def _load_user(role, user_id):
    table, column = ID_COLUMNS[role]
    try:
        rows = supabase.table(table).select(LIGHT_COLUMNS.get(role, "*")).eq(column, user_id).execute().data
    except Exception:
        rows = supabase.table(table).select("*").eq(column, user_id).execute().data
    if not rows:
        return None
    row = rows[0]
    if row.get("is_archived"):
        return None
    if role == "student":
        row = dict(row)
        for name in ("face_embedding", "voice_embedding"):
            try:
                row[name] = decode_embedding(row.get(name))
            except Exception:
                row[name] = None
    return row


def _restore():
    role = st.query_params.get(TAB_PARAM)
    if role not in DATA_KEYS:
        return
    token = st.context.cookies.get(f"{COOKIE}_{role}")
    payload = _read_token(token) if token else None
    if not payload or payload["r"] != role:
        return
    user = _load_user(role, payload["i"])
    if not user:
        return
    st.session_state[DATA_KEYS[role]] = user
    st.session_state["login_type"] = role
    st.session_state["user_role"] = role
    st.session_state["is_logged_in"] = True
    st.session_state["_cookie_for"] = (role, payload["i"])


def sync():
    """Call once at the top of every run, before the screens are drawn."""
    state = st.session_state

    cleared = state.pop("_clear_cookie", None)
    if cleared:
        _cookie_script(cleared, "", 0)

    role = state.get("login_type")
    data = state.get(DATA_KEYS.get(role)) if role else None

    if data is None and not state.get("_signed_out"):
        try:
            _restore()
        except Exception:
            return
        role = state.get("login_type")
        data = state.get(DATA_KEYS.get(role)) if role else None

    if not data:
        return

    _, id_column = ID_COLUMNS[role]
    marker = (role, data.get(id_column))
    if state.get("_cookie_for") != marker:
        _cookie_script(role, _make_token(role, marker[1]), LIFETIME_HOURS[role] * 3600)
        state["_cookie_for"] = marker
    try:
        if st.query_params.get(TAB_PARAM) != role:
            st.query_params[TAB_PARAM] = role
    except Exception:
        pass
    state["_signed_out"] = False


def forget():
    """Call when the user logs out."""
    role = st.session_state.get("login_type") or st.session_state.get("user_role")
    st.session_state["_clear_cookie"] = role if role in DATA_KEYS else None
    st.session_state["_signed_out"] = True
    try:
        st.query_params.pop(TAB_PARAM, None)
    except Exception:
        pass
    st.session_state.pop("_cookie_for", None)
