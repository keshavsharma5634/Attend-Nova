import time

import numpy as np
import streamlit as st
from PIL import Image

from src.components.dashboard_layout import greeting_card, id_card, sidebar_nav, stat_tiles
from src.components.page_footer import footer_dashboard
from src.components.header import header_dashboard
from src.components.profile_page import student_profile_page
from src.components.qr_enroll import qr_enroll_dialog
from src.components.student_leave import leave_application_dialog, leave_history_section
from src.components.subject_calendar import student_subject_calendar_dialog
from src.components.calendar_notices import holiday_notice
from src.components.student_assistant import assistant_page
from src.components.substitute_notices import substitute_notice
from src.components.timetable_view import subjects_with_teachers, week_view
from src.components.student_insights import badges_section, planner_section, today_classes_section
from src.components.subject_card import subject_card
from src.database.admin_db import get_setting, log_device_event
from src.database.schedule_db import min_attendance
from src.database.db import (
    get_all_students,
    get_student_attendance,
    get_student_subjects,
    student_pin_login_checked,
)
from src.pipelines.face_pipeline import MATCH_THRESHOLD, get_face_embeddings, predict_attendance
from src.ui.base_layout import style_background_dashboard, style_base_layout
from src.ui.theme import apply_theme
from src.utils.attendance_calendar import percentage, student_percentage, student_summary
from src.utils.batch import row_label
from src.utils.liveness import CHALLENGES, challenge_passed, get_landmarks, pick_challenge
from src.utils.security import client_ip, device_id, session_expired


def student_dashboard():
    student_data = st.session_state.student_data
    student_id = student_data["student_id"]

    page = sidebar_nav(
        [
            ("dashboard", "Dashboard", ":material/dashboard:"),
            ("subjects", "My Subjects", ":material/menu_book:"),
            ("timetable", "Timetable", ":material/calendar_view_week:"),
            ("planner", "Attendance Planner", ":material/insights:"),
            ("assistant", "Ask AI", ":material/smart_toy:"),
            ("badges", "Streaks & Badges", ":material/local_fire_department:"),
            ("leave", "Leave", ":material/event_busy:"),
            ("profile", "Profile", ":material/account_circle:"),
        ],
        "student_page",
        "student_data",
        "dashboard",
    )

    if page == "profile":
        student_profile_page(student_data)
        footer_dashboard()
        return

    if page == "leave":
        st.markdown('<div class="page-hero"><h1>Leave</h1><p>Apply for leave and track its status</p></div>', unsafe_allow_html=True)
        if st.button("Apply for Leave", type="primary", icon=":material/edit_calendar:", key="apply_leave_page_btn"):
            leave_application_dialog(student_data)
        leave_history_section(student_id)
        footer_dashboard()
        return

    # Secure database interaction layer
    subjects = []
    logs = []
    with st.spinner("Loading your enrolled subjects.."):
        max_retries = 3
        for attempt in range(max_retries):
            try:
                subjects = get_student_subjects(student_id)
                logs = get_student_attendance(student_id)
                break
            except Exception:
                if attempt < max_retries - 1:
                    time.sleep(1)
                    continue
                else:
                    st.error("Database handshake timed out. Please check your network connection.")
                    if st.button("🔄 Retry Connection"):
                        st.rerun()
                    return

    logs_by_subject = {}
    for log in logs:
        logs_by_subject.setdefault(log["subject_id"], []).append(log)

    subject_by_id = {n["subjects"]["subject_id"]: n["subjects"] for n in subjects}

    totals = [student_summary(logs_by_subject.get(n["subjects"]["subject_id"], [])) for n in subjects]
    attended_total = sum(x[0] for x in totals)
    sessions_total = sum(x[1] for x in totals)
    leave_total = sum(x[2] for x in totals)
    overall = percentage(attended_total, sessions_total, leave_total) or 0
    target = min_attendance()
    overall_color = "var(--an-good)" if overall >= target else "var(--an-bad)"

    if page == "dashboard":
        greeting_card(student_data["name"], ["Student", f"{len(subjects)} subjects"])
        info_col, stats_col = st.columns([1, 1.6], gap="medium")
        with info_col:
            id_card(
                student_data["name"],
                "STUDENT",
                [
                    ("Enrollment", student_data.get("enrollment_no") or "-"),
                    ("Course", student_data.get("course") or "-"),
                    ("Batch", row_label(student_data) or "Not set"),
                    ("Section", student_data.get("section") or "-"),
                ],
                f"{len(subjects)} subjects",
                "Overall",
                f"{overall:.0f}%",
            )
        with stats_col:
            stat_tiles(
                [
                    {"icon": "📊", "label": "Overall attendance", "value": f"{overall:.0f}%", "color": overall_color, "hint": f"Minimum required: {target}%"},
                    {"icon": "✅", "label": "Classes attended", "value": attended_total},
                    {"icon": "📅", "label": "Total classes", "value": sessions_total},
                    {"icon": "🌴", "label": "Approved leave days", "value": leave_total},
                ]
            )

        today_classes_section(subject_by_id)
        substitute_notice("student", subject_ids=list(subject_by_id))
        holiday_notice(list(subject_by_id.values()))
        footer_dashboard()
        return

    if page == "timetable":
        st.markdown('<div class="page-hero"><h1>Timetable</h1><p>Your weekly classes, rooms and teachers</p></div>', unsafe_allow_html=True)
        week_view(subjects_with_teachers(subject_by_id), "student")
        footer_dashboard()
        return

    if page == "assistant":
        assistant_page(student_data, subject_by_id, logs_by_subject, target)
        footer_dashboard()
        return

    if page == "planner":
        st.markdown('<div class="page-hero"><h1>Attendance Planner</h1><p>How many classes you can miss, or must attend, in each subject</p></div>', unsafe_allow_html=True)
        planner_section({sid: sub["name"] for sid, sub in subject_by_id.items()}, logs_by_subject, target)
        footer_dashboard()
        return

    if page == "badges":
        st.markdown('<div class="page-hero"><h1>Streaks &amp; Badges</h1><p>Keep attending to unlock them all</p></div>', unsafe_allow_html=True)
        badges_section(logs, target)
        footer_dashboard()
        return

    # page == "subjects"
    if True:
        with st.container(key="actionbar"):
            c3, c4 = st.columns([2, 1], vertical_alignment="center")
        with c3:
            st.header("Your Enrolled Subjects")
        with c4:
            if st.button("Scan QR to enroll", icon=":material/qr_code_scanner:", type="primary", use_container_width=True, key="scan_qr_btn"):
                qr_enroll_dialog(student_id)

        if subjects:
            with st.container(key="cardgrid"):
                for i, sub_node in enumerate(subjects):
                    sub = sub_node["subjects"]
                    sid = sub["subject_id"]
                    percent, class_days, attended_days = student_percentage(logs_by_subject.get(sid, []))

                    def create_card_actions(course_id, course_name):
                        def card_actions():
                            if st.button(
                                "View attendance calendar",
                                icon=":material/calendar_month:",
                                key=f"cal_{course_id}",
                                type="primary",
                                width="stretch",
                            ):
                                student_subject_calendar_dialog(student_id, subject_by_id[course_id])
                        return card_actions

                    subject_card(
                        name=sub["name"],
                        code=sub["subject_code"],
                        section=sub["section"],
                        stats=[
                            ("📅", 'Classes', class_days),
                            ("✅", 'Attended', attended_days),
                        ],
                        percent=percent,
                        footer_callback=create_card_actions(sid, sub["name"]),
                    )
        else:
            st.info("You are not enrolled in any subject yet. Scan the QR code shown by your teacher, or ask the college office.")
    footer_dashboard()


def _finish_login(student, method):
    """Marks the student as logged in and records the device for proxy detection."""
    st.session_state.is_logged_in = True
    st.session_state.user_role = "student"
    st.session_state.student_data = student
    log_device_event(student["student_id"], f"login_{method}", device_id(), client_ip())
    for key in ("fl_candidate", "fl_challenge", "fl_first"):
        st.session_state.pop(key, None)
    st.rerun()


def _reset_face_login():
    for key in ("fl_candidate", "fl_challenge", "fl_first"):
        st.session_state.pop(key, None)
    st.session_state["fl_round"] = st.session_state.get("fl_round", 0) + 1
    st.rerun()


def _liveness_required():
    try:
        return get_setting("liveness_required", "1") == "1"
    except Exception:
        return True


def _face_login():
    round_id = st.session_state.get("fl_round", 0)
    candidate = st.session_state.get("fl_candidate")

    if candidate is None:
        photo = st.camera_input("Position your face in the center", key=f"login_cam_1_{round_id}")
        if not photo:
            return
        img = np.array(Image.open(photo).convert("RGB"))
        with st.spinner("AI is scanning..."):
            detected, _, num_faces = predict_attendance(img)
        if num_faces == 0:
            st.warning("Face not found!")
        elif num_faces > 1:
            st.warning("Multiple faces found. Only you should be in the photo.")
        elif not detected:
            st.error("Face not recognized. If you are a new student, please contact the college office to register your face.")
        else:
            student_id = list(detected.keys())[0]
            student = next((s for s in get_all_students() if s["student_id"] == student_id), None)
            if not student:
                st.error("Your account is not active. Please contact the college office.")
            elif not _liveness_required():
                _finish_login(student, "face")
            else:
                landmarks = get_landmarks(img)
                if landmarks is None:
                    st.warning("Could not read your face clearly. Try again in better light.")
                else:
                    st.session_state["fl_candidate"] = student
                    st.session_state["fl_challenge"] = pick_challenge()
                    st.session_state["fl_first"] = landmarks
                    st.rerun()
        return

    challenge = st.session_state["fl_challenge"]
    st.success(f"Almost done, {candidate['name']}. Now: **{CHALLENGES[challenge]}** and take another photo.")
    photo = st.camera_input("Second photo", key=f"login_cam_2_{round_id}", label_visibility="collapsed")
    if st.button("Start again", key="fl_restart", type="tertiary"):
        _reset_face_login()
    if not photo:
        return

    img = np.array(Image.open(photo).convert("RGB"))
    landmarks = get_landmarks(img)
    if landmarks is None:
        st.warning("Could not read exactly one face. Try again.")
        return
    passed, reason = challenge_passed(challenge, st.session_state["fl_first"], landmarks)
    if not passed:
        st.error(reason)
        return

    encodings = get_face_embeddings(img)
    stored = candidate.get("face_embedding")
    if not encodings or not stored:
        st.error("Could not verify your face. Please try again.")
        return
    # The head is turned or the eyes are closed in this photo, so the limit is a little looser than for the first photo.
    if float(np.linalg.norm(np.array(stored) - np.array(encodings[0]))) > MATCH_THRESHOLD + 0.1:
        st.error("This does not look like the same person. Please start again.")
        return
    _finish_login(candidate, "face")


def student_screen():
    style_background_dashboard()
    style_base_layout()

    apply_theme()

    # ─── RELOAD SESSION PERSISTENCE ───
    if st.session_state.get("is_logged_in") and st.session_state.get("student_data"):
        if session_expired("student"):
            from src.utils.session_persist import forget
            forget()
            for key in ("is_logged_in", "student_data", "student_page"):
                st.session_state.pop(key, None)
            st.session_state["idle_logout_notice"] = True
            st.rerun()
        student_dashboard()
        return

    nav_col1, nav_col2 = st.columns([3, 1], vertical_alignment="center")
    with nav_col1:
        header_dashboard()
    with nav_col2:
        if st.button("Back", key="ui_back_btn_fixed", type="secondary", width="stretch"):
            st.session_state["login_type"] = None
            st.rerun()

    if st.session_state.pop("idle_logout_notice", False):
        st.warning("You were signed out because of inactivity.")

    with st.container(key="loginbox"):
        st.markdown(
            '<div class="page-hero"><h1>Login using FaceID</h1><p>Look at the camera to sign in</p></div>',
            unsafe_allow_html=True,
        )

        _face_login()

        with st.expander("Trouble with FaceID? Login with Username & PIN instead"):
            pin_username = st.text_input("Username", key="student_pin_login_username")
            pin_value = st.text_input("PIN", type="password", key="student_pin_login_pin")
            if st.button("Login with PIN", key="student_pin_login_btn", type="primary"):
                if not pin_username or not pin_value:
                    st.error("Please enter both username and PIN!")
                else:
                    student, error = student_pin_login_checked(pin_username, pin_value)
                    if student:
                        _finish_login(student, "pin")
                    else:
                        st.error(error or "Incorrect username or PIN!")

        st.caption("New student? Your face, username and PIN are set up by the college office.")
    footer_dashboard()
