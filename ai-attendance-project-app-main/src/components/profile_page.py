"""
Full-page profile screens. Student and teacher details are managed by the college admin,
so these pages are read-only except for changing the own PIN or password.
"""

import html
import time

import streamlit as st

from src.database.db import get_student_profile, update_student_pin, update_teacher_password
from src.utils.batch import row_label

SESSION_KEYS_TO_CLEAR = ("student_page", "admin_page", "current_teacher_tab", "show_profile", "welcome_toast_shown")


def logout(role_key):
    """Clears the session for the given role ("student_data" or "teacher_data") and returns to the start."""
    from src.utils.session_persist import forget

    forget()
    st.session_state["is_logged_in"] = False
    st.session_state.pop(role_key, None)
    if role_key == "student_data":
        st.session_state["login_type"] = None
    for key in SESSION_KEYS_TO_CLEAR:
        st.session_state.pop(key, None)
    st.rerun()


def _title():
    st.markdown(
        '<div class="page-hero"><h1>Profile settings</h1><p>Manage your account details</p></div>',
        unsafe_allow_html=True,
    )


def _logout_panel(role_key, button_key):
    with st.container(key="panel_account"):
        st.markdown("#### Account")
        if st.button("Logout", icon=":material/logout:", key=button_key, type="secondary", width="stretch"):
            logout(role_key)


def _kv_panel(title, pairs, key):
    """Read-only panel with label/value pairs (details are managed by the college admin)."""
    rows = "".join(
        f'<div class="kv-item"><span>{html.escape(str(label))}</span><b>{html.escape(str(value) if value not in (None, "") else "-")}</b></div>'
        for label, value in pairs
    )
    with st.container(key=key):
        st.markdown(f"#### {title}")
        st.markdown(f'<div class="kv-grid">{rows}</div>', unsafe_allow_html=True)


def student_profile_page(student_data):
    student_id = student_data["student_id"]
    fresh = get_student_profile(student_id) or student_data

    _title()
    st.caption("These details are entered by the college office. To correct anything, please contact the office.")

    _kv_panel("Academic credentials & enrollment", [
        ("Enrollment no.", fresh.get("enrollment_no")),
        ("Course", fresh.get("course")),
        ("Branch", fresh.get("branch")),
        ("Semester", fresh.get("semester")),
        ("Session", fresh.get("session_label")),
        ("Section", fresh.get("section")),
        ("Batch", row_label(fresh)),
    ], "panel_academic")

    _kv_panel("Personal details", [
        ("Full name", fresh.get("name")),
        ("Date of birth", fresh.get("dob")),
        ("Gender", fresh.get("gender")),
        ("Mobile", fresh.get("phone")),
        ("Email", fresh.get("email")),
        ("Username", fresh.get("username")),
    ], "panel_personal")

    _kv_panel("Parent / guardian", [
        ("Father's name", fresh.get("father_name")),
        ("Mother's name", fresh.get("mother_name")),
        ("Parent mobile", fresh.get("parent_mobile")),
        ("Parent email", fresh.get("parent_email")),
    ], "panel_parent")

    _kv_panel("Address", [("Address", fresh.get("address"))], "panel_address")

    with st.container(key="panel_security"):
        st.markdown("#### Change PIN")
        current_pin = st.text_input("Current PIN", type="password", key="change_pin_current_page")
        new_pin = st.text_input("New PIN (4 to 8 digits)", type="password", key="change_pin_new_page")
        confirm_pin = st.text_input("Confirm new PIN", type="password", key="change_pin_confirm_page")
        if st.button("Update PIN", key="update_student_pin_page", type="primary", width="stretch"):
            if not current_pin or not new_pin or not confirm_pin:
                st.error("Please fill all PIN fields!")
            elif not new_pin.isdigit() or not 4 <= len(new_pin) <= 8:
                st.error("The PIN must be 4 to 8 digits.")
            elif new_pin != confirm_pin:
                st.error("New PINs don't match!")
            elif update_student_pin(student_id, current_pin, new_pin):
                st.toast("PIN updated successfully!")
                time.sleep(0.5)
                st.rerun()
            else:
                st.error("Current PIN is incorrect!")

    _logout_panel("student_data", "student_logout_page")


def teacher_profile_page(teacher_data):
    from src.components.teacher_leaves import teacher_signature_settings

    teacher_id = teacher_data["teacher_id"]

    _title()
    st.caption("Your account details are managed by the college admin.")

    _kv_panel("Personal details", [
        ("Full name", teacher_data.get("name")),
        ("Username", teacher_data.get("username")),
        ("Email", teacher_data.get("email")),
        ("Mobile", teacher_data.get("mobile_number")),
    ], "panel_personal")

    with st.container(key="panel_security"):
        st.markdown("#### Change password")
        current_pass = st.text_input("Current Password", type="password", key="change_pass_current_page")
        new_pass = st.text_input("New Password (min 6 characters)", type="password", key="change_pass_new_page")
        confirm_pass = st.text_input("Confirm New Password", type="password", key="change_pass_confirm_page")
        if st.button("Update password", key="update_teacher_pass_page", type="primary", width="stretch"):
            if not current_pass or not new_pass or not confirm_pass:
                st.error("Please fill all password fields!")
            elif len(new_pass) < 6:
                st.error("The new password must have at least 6 characters.")
            elif new_pass != confirm_pass:
                st.error("New passwords don't match!")
            elif update_teacher_password(teacher_id, current_pass, new_pass):
                st.toast("Password updated successfully!")
                time.sleep(0.5)
                st.rerun()
            else:
                st.error("Current password is incorrect!")

    with st.container(key="panel_signature"):
        st.markdown("#### Digital signature")
        teacher_signature_settings(teacher_id)

    _logout_panel("teacher_data", "teacher_logout_page")
