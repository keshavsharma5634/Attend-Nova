import streamlit as st

from src.ui.base_layout import style_background_dashboard, style_base_layout
from src.ui.theme import apply_theme

from src.components.header import header_dashboard
from src.components.profile_page import teacher_profile_page
from src.components.dashboard_layout import sidebar_nav, greeting_card, id_card, stat_tiles
from src.components.page_footer import footer_dashboard
from src.components.calendar_notices import holiday_notice
from src.components.substitute_notices import substitute_notice
from src.components.timetable_view import subjects_with_teachers, week_view
from src.components.subject_card import subject_card
from src.components.subject_calendar import teacher_subject_calendar_dialog
from src.components.subject_report import teacher_subject_report_dialog
from src.components.attendance_disputes import teacher_disputes_dialog
from src.database.dispute_db import get_pending_disputes_for_teacher
from src.database.calendar_db import get_teacher_logs, get_subject_roster
from src.utils.attendance_calendar import subject_average_percentage
from src.database.db import teacher_login_checked, get_teacher_subjects, get_attendance_for_teacher
from src.database.admin_db import allowed_networks, get_suspicious_devices
from src.utils.admin_logic import ip_allowed
from src.utils.security import client_ip, session_expired
from src.components.dialog_share_subject import share_subject_dialog
from src.components.dialog_add_photo import add_photos_dialog
from src.utils.time_utils import now_ist, now_ist_isoformat
from src.pipelines.face_pipeline import predict_attendance
from src.components.dialog_attendance_results import apply_detected, attendance_roll, show_email_errors
import numpy as np

from datetime import datetime

import pandas as pd

from src.database.config import supabase


from src.components.dialog_voice_attendance import voice_attendance_dialog
from src.utils.email_otp import generate_otp, send_otp_email
from src.components.attendance_records import teacher_tab_attendance_records
from src.components.teacher_leaves import teacher_tab_leave_requests, teacher_signature_settings
from src.database.leave_db import count_pending_leaves_for_teacher
from src.utils.parallel import result_or, run_parallel
import html

from src.components.substitute_ui import substitute_panel
from src.components.table_ui import render_table
from src.database.schedule_db import holiday_for, list_slots, list_substitutions, min_attendance, substituted_subjects, timetable_mode
from src.utils import timetable as tt
from src.utils.insights import predict_rows

# Cached reads keep every click fast. Admin changes and saved attendance clear the cache.
_cached_subjects = st.cache_data(ttl=300, show_spinner=False)(get_teacher_subjects)
_cached_pending_leaves = st.cache_data(ttl=20, show_spinner=False)(count_pending_leaves_for_teacher)
_cached_roster = st.cache_data(ttl=300, show_spinner=False)(get_subject_roster)


def teacher_screen():
    style_background_dashboard()
    style_base_layout()

    apply_theme()

    if "teacher_data" in st.session_state:
        if session_expired("teacher"):
            from src.utils.session_persist import forget
            forget()
            for key in ("teacher_data", "is_logged_in", "current_teacher_tab"):
                st.session_state.pop(key, None)
            st.session_state["idle_logout_notice"] = True
            st.rerun()
        teacher_dashboard()
    else:
        teacher_screen_login()


def teacher_dashboard():
    teacher_data = st.session_state.teacher_data
    teacher_id = teacher_data['teacher_id']
    teacher_name = teacher_data['name']
    teacher_username = teacher_data.get('username', 'N/A')
    teacher_email = teacher_data.get('email', 'Not added')
    teacher_mobile = teacher_data.get('mobile_number', 'Not added')

    pending_count = _cached_pending_leaves(teacher_id)
    leave_label = f"Leave Requests ({pending_count})" if pending_count else "Leave Requests"

    tab = sidebar_nav(
        [
            ("dashboard", "Dashboard", ":material/dashboard:"),
            ("take_attendance", "Take Attendance", ":material/ar_on_you:"),
            ("manage_subjects", "Manage Subjects", ":material/book_ribbon:"),
            ("my_timetable", "My Timetable", ":material/calendar_view_week:"),
            ("substitute", "Substitute Class", ":material/swap_horiz:"),
            ("attendance_records", "Attendance Records", ":material/cards_stack:"),
            ("leave_requests", leave_label, ":material/event_busy:"),
            ("profile", "Profile", ":material/account_circle:"),
        ],
        "current_teacher_tab",
        "teacher_data",
        "dashboard",
    )

    # ─── SECURE TAB ROUTING ───
    if tab == "dashboard":
        teacher_tab_dashboard(teacher_data, pending_count)
    elif tab == "profile":
        teacher_profile_page(teacher_data)
    elif tab == "take_attendance":
        teacher_tab_take_attendance()
    elif tab == "manage_subjects":
        teacher_tab_manage_subjects()
    elif tab == "my_timetable":
        teacher_tab_timetable()
    elif tab == "substitute":
        teacher_tab_substitute()
    elif tab == "attendance_records":
        teacher_tab_attendance_records()
    elif tab == "leave_requests":
        teacher_tab_leave_requests()

    footer_dashboard()

def teacher_tab_dashboard(teacher_data, pending_leaves):
    teacher_id = teacher_data["teacher_id"]
    subjects_future, disputes_future, logs_future = run_parallel(
        lambda: _cached_subjects(teacher_id),
        lambda: get_pending_disputes_for_teacher(teacher_id),
        lambda: get_teacher_logs(teacher_id),
    )
    subjects = result_or(subjects_future, [])
    students = sum(s.get("total_students", 0) or 0 for s in subjects)
    pending_disputes = len(result_or(disputes_future, []))

    roster_ids, rosters = set(), {}
    for sub, future in zip(subjects, run_parallel(*[(lambda sid=sub["subject_id"]: _cached_roster(sid)) for sub in subjects])):
        rosters[sub["subject_id"]] = result_or(future, [])
        roster_ids.update(row["student_id"] for row in rosters[sub["subject_id"]])
    try:
        flagged = get_suspicious_devices(hours=24, student_ids=roster_ids)
    except Exception:
        flagged = {}

    greeting_card(teacher_data["name"], ["Teacher", f"{len(subjects)} subjects"])
    info_col, stats_col = st.columns([1, 1.6], gap="medium")
    with info_col:
        id_card(
            teacher_data["name"],
            "TEACHER",
            [
                ("Username", teacher_data.get("username", "-")),
                ("Email", teacher_data.get("email") or "Not added"),
                ("Mobile", teacher_data.get("mobile_number") or "Not added"),
            ],
            f"{len(subjects)} subjects",
            "Students",
            students,
        )
    with stats_col:
        stat_tiles(
            [
                {"icon": "📚", "label": "Subjects", "value": len(subjects)},
                {"icon": "🎓", "label": "Students enrolled", "value": students},
                {"icon": "📝", "label": "Pending leave requests", "value": pending_leaves, "color": "var(--an-warn)" if pending_leaves else None},
                {"icon": "⚖️", "label": "Pending disputes", "value": pending_disputes, "color": "var(--an-warn)" if pending_disputes else None},
            ]
        )

    _today_schedule_card(teacher_id, subjects)
    substitute_notice("teacher", teacher_id=teacher_id)
    holiday_notice(subjects)
    _prediction_card(subjects, rosters, result_or(logs_future, []))

    if flagged:
        names = {}
        for sub in subjects:
            for row in _cached_roster(sub["subject_id"]):
                names[row["student_id"]] = row["name"]
        with st.container(border=True):
            st.markdown("#### Suspicious logins (last 24 hours)")
            st.caption("The same browser was used to sign in as several different students. This can mean proxy attendance.")
            for ids in flagged.values():
                st.write("• " + ", ".join(names.get(i, f"Student {i}") for i in ids))


def _today_schedule_card(teacher_id, subjects):
    """Today's classes of this teacher, including classes covered for another teacher."""
    try:
        now = now_ist()
        today = now.date().isoformat()
        covered = substituted_subjects(teacher_id)
        handed = {r["subject_id"]: r for r in list_substitutions(teacher_id=teacher_id)
                  if r["original_teacher_id"] == teacher_id and r["on_date"] == today}
        known = {s["subject_id"]: s for s in list(subjects) + covered}
        slots = tt.slots_on(list_slots(tuple(known)), now.weekday())
    except Exception:
        return
    slots = [s for s in slots if (holiday_for(known[s["subject_id"]]) or {}).get("kind") != "holiday"]
    if not slots:
        return
    covered_ids = {s["subject_id"] for s in covered}
    rows = []
    for slot in slots:
        subject = known[slot["subject_id"]]
        note = ""
        if slot["subject_id"] in covered_ids:
            note = f" &middot; Substitute for {html.escape(subject.get('substitute_for', ''))}"
        elif slot["subject_id"] in handed:
            note = f" &middot; Handed to {html.escape(handed[slot['subject_id']]['substitute_name'])}"
        if slot.get("room"):
            note += f" &middot; Room {html.escape(slot['room'])}"
        rows.append(
            f'<div class="an-today-row"><span class="an-today-time">{tt.clock(slot["start_time"])} - {tt.clock(slot["end_time"])}</span>'
            f'<span><b>{html.escape(subject["name"])}</b>{note}</span></div>'
        )
    st.markdown(f'<div class="an-today"><div class="an-today-title">Today\'s classes</div>{"".join(rows)}</div>', unsafe_allow_html=True)


def _prediction_card(subjects, rosters, logs):
    """Students above the minimum now who are likely to fall below it soon."""
    try:
        target = min_attendance()
        students, links = {}, []
        for subject_id, rows in rosters.items():
            for row in rows:
                students[row["student_id"]] = {"name": row["name"]}
                links.append((row["student_id"], subject_id))
        rows = predict_rows(students, {s["subject_id"]: s for s in subjects}, links, logs, target)
    except Exception:
        return
    if not rows:
        return
    with st.container(border=True):
        st.markdown(f"#### Likely to drop below {target}% soon")
        st.caption("They are above the minimum now, but their last few classes would take them below it within about 8 classes.")
        render_table(
            pd.DataFrame([{"Student": r["name"], "Subject": r["subject"], "Now %": r["current"], "Expected %": r["predicted"], "Last classes %": r["recent"]} for r in rows]),
            percent_column=["Expected %", "Now %", "Last classes %"], percent_limit=target, height=320,
        )


def teacher_tab_take_attendance():
    teacher_id = st.session_state.teacher_data['teacher_id']

    st.header('Take Attendance')
    show_email_errors()

    try:
        networks = allowed_networks()
    except Exception:
        networks = []
    if not ip_allowed(client_ip(), networks):
        st.error("Attendance can only be taken from the college network. Please connect to the college WiFi.")
        return

    if 'attendance_images' not in st.session_state:
        st.session_state.attendance_images = []

    with st.spinner("📚 Loading subjects..."):
        own_subjects = _cached_subjects(teacher_id)
        try:
            covered = substituted_subjects(teacher_id)
        except Exception:
            covered = []

    own_ids = {s["subject_id"] for s in own_subjects}
    subjects = list(own_subjects) + [s for s in covered if s["subject_id"] not in own_ids]
    covered_ids = {s["subject_id"] for s in covered} - own_ids

    if not subjects:
        st.warning('You have no subjects yet. The college admin creates subjects for you.')
        return

    def subject_label(s):
        extra = f" (Substitute for {s.get('substitute_for', 'another teacher')})" if s["subject_id"] in covered_ids else ""
        return f"{s['name']} - {s['subject_code']}{extra}"

    subject_options = {subject_label(s): s['subject_id'] for s in subjects}

    # Timetable: open the class that is running right now by default
    try:
        mode = timetable_mode()
        slots_by_subject = {}
        for slot in list_slots(tuple(subject_options.values())):
            slots_by_subject.setdefault(slot["subject_id"], []).append(slot)
    except Exception:
        mode, slots_by_subject = "off", {}
    now = now_ist()
    running_now = next((label for label, sid in subject_options.items() if tt.current_slot(slots_by_subject.get(sid, []), now)), None)
    state_key = "take_attendance_subject"
    if st.session_state.get(state_key) not in subject_options:
        st.session_state[state_key] = running_now or next(iter(subject_options))

    selected_subject_label = st.selectbox('Subject', options=list(subject_options.keys()), key=state_key)
    selected_subject_id = subject_options[selected_subject_label]

    blocked = False
    chosen_subject = next((s for s in subjects if s["subject_id"] == selected_subject_id), {})
    day_off = holiday_for(chosen_subject)
    if day_off and day_off.get("kind") == "holiday":
        st.error(f"Today is a holiday: {day_off['title']}. Attendance is blocked so it does not count against students.")
        blocked = True
    elif day_off:
        st.info(f"Today is marked as an exam day: {day_off['title']}.")
    chosen_slots = slots_by_subject.get(selected_subject_id, [])
    running = tt.current_slot(chosen_slots, now)
    if running:
        st.success(f"Class running now: {tt.clock(running['start_time'])} - {tt.clock(running['end_time'])}" + (f" in {running['room']}" if running.get("room") else ""))
    elif chosen_slots and mode != "off" and selected_subject_id not in covered_ids:
        upcoming = tt.next_slot(chosen_slots, now)
        message = f"No class of this subject is scheduled right now. Next class: {tt.slot_label(upcoming)}."
        if mode == "block":
            st.error(message + " Attendance is blocked outside class time.")
            blocked = True
        else:
            st.warning(message)

    # Face and voice are shortcuts: they tick the roll call below.
    has_photos = bool(st.session_state.attendance_images)
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        if st.button('Add Photos', type='primary', icon=':material/photo_prints:', width='stretch', disabled=blocked):
            add_photos_dialog()
    with c2:
        if st.button('Run Face Analysis', width='stretch', type='secondary', icon=':material/analytics:', disabled=blocked):
            if not has_photos:
                st.error("Please add classroom photos first using the 'Add Photos' button.")
            else:
                with st.spinner('Scanning classroom photos...'):
                    seen = {}
                    for idx, img in enumerate(st.session_state.attendance_images):
                        detected, _, _ = predict_attendance(np.array(img.convert('RGB')))
                        for found_id in (detected or {}).keys():
                            seen.setdefault(int(found_id), []).append(f"Photo {idx + 1}")
                ticked = apply_detected(selected_subject_id, {sid: ", ".join(photos) for sid, photos in seen.items()})
                if ticked:
                    st.toast(f"{ticked} student(s) found and ticked.")
                    st.rerun()
                st.warning("No enrolled student was recognised in these photos. You can still tick students by hand below.")
    with c3:
        if st.button('Use Voice Attendance', type='secondary', width='stretch', icon=':material/mic:', disabled=blocked):
            voice_attendance_dialog(selected_subject_id)
    with c4:
        if st.button('Clear photos', width='stretch', type='primary', icon=':material/delete:', disabled=not has_photos):
            st.session_state.attendance_images = []
            st.toast("Photos cleared.")
            st.rerun()

    if has_photos:
        with st.expander(f"Classroom photos ({len(st.session_state.attendance_images)})"):
            gallery_cols = st.columns(4)
            for idx, img in enumerate(st.session_state.attendance_images):
                with gallery_cols[idx % 4]:
                    st.image(img, width='stretch', caption=f'Photo {idx + 1}')

    st.divider()
    attendance_roll(selected_subject_id, blocked)


def teacher_tab_timetable():
    teacher = st.session_state.teacher_data
    st.header("My Timetable")
    st.caption("Only the classes of your own subjects. The admin sets the times.")
    own = _cached_subjects(teacher["teacher_id"])
    week_view(subjects_with_teachers([s["subject_id"] for s in own]), "teacher")


def teacher_tab_substitute():
    teacher = st.session_state.teacher_data
    teacher_id = teacher['teacher_id']

    st.header('Substitute Class')
    st.caption("Hand one of your classes to another teacher for a day, or see the classes you will cover.")

    try:
        covering = [r for r in list_substitutions(teacher_id=teacher_id) if r["substitute_teacher_id"] == teacher_id]
    except Exception:
        covering = []
    if covering:
        st.markdown("#### Classes you will cover")
        render_table(pd.DataFrame([{"Date": r["on_date"], "Time": r.get("class_time") or "No time set", "Subject": r["subject"], "For teacher": r["original_name"], "Reason": r.get("reason") or ""} for r in covering]))

    own_subjects = _cached_subjects(teacher_id)
    if not own_subjects:
        st.info("You have no subjects yet.")
        return
    st.markdown("#### Hand a class to another teacher")
    labels = {f"{s['name']} - {s['subject_code']}": s for s in own_subjects}
    subject = labels[st.selectbox("Subject", list(labels), key="substitute_subject")]
    substitute_panel(f"teacher:{teacher.get('username', teacher_id)}", subject, teacher_id, f"tch_sub_{subject['subject_id']}")


def teacher_tab_manage_subjects():
    teacher_id = st.session_state.teacher_data['teacher_id']

    st.header('Manage Subjects', width='stretch')
    st.caption("Subjects and their students are managed by the college admin.")

    # LIST all SUBJECTS
    with st.spinner(" Loading subjects..."):
        subjects = _cached_subjects(teacher_id)

    if subjects:
        all_logs = get_teacher_logs(teacher_id)
        logs_by_subject = {}
        for log in all_logs:
            logs_by_subject.setdefault(log["subject_id"], []).append(log)

        try:
            pending_disputes = {}
            for dispute in get_pending_disputes_for_teacher(teacher_id):
                pending_disputes[dispute["subject_id"]] = pending_disputes.get(dispute["subject_id"], 0) + 1
        except Exception:
            pending_disputes = {}

        with st.container(key="cardgrid"):
            for index, sub in enumerate(subjects):
                class_percent, _ = subject_average_percentage(logs_by_subject.get(sub['subject_id'], []))

                stats = [
                    ("🫂", "Students", sub['total_students']),
                    ("🕰️", "Classes", sub['total_classes']),
                ]

                def card_actions(sub=sub):
                    if st.button(
                        "View attendance calendar",
                        key=f"cal_{sub['subject_id']}",
                        type="primary",
                        icon=":material/calendar_month:",
                        width="stretch",
                    ):
                        teacher_subject_calendar_dialog(teacher_id, sub)

                    col_report, col_disputes, col_share = st.columns(3)

                    with col_report:
                        if st.button(
                            "Report",
                            key=f"report_{sub['subject_id']}",
                            icon=":material/groups:",
                            width="stretch",
                            help="Student report and export",
                        ):
                            teacher_subject_report_dialog(teacher_id, sub)

                    with col_disputes:
                        dispute_count = pending_disputes.get(sub['subject_id'], 0)
                        if st.button(
                            f"Disputes ({dispute_count})",
                            key=f"disputes_{sub['subject_id']}",
                            icon=":material/flag:",
                            width="stretch",
                            help="Attendance disputes from students",
                        ):
                            teacher_disputes_dialog(teacher_id, sub)

                    with col_share:
                        if st.button(
                            "QR",
                            key=f"share_{sub['subject_code']}",
                            icon=":material/share:",
                            width="stretch",
                            help="Show the enrollment QR code",
                        ):
                            share_subject_dialog(sub)

                subject_card(
                    name=sub['name'],
                    code=sub['subject_code'],
                    section=sub['section'],
                    stats=stats,
                    footer_callback=card_actions,
                    percent=class_percent,
                    percent_label="Class average attendance"
                )
    else:
        st.info("NO SUBJECTS FOUND. CREATE ONE ABOVE")

def login_teacher(username, password):
    """Returns (ok, error_message)."""
    if not username or not password:
        return False, "Please enter your username and password."

    teacher, error = teacher_login_checked(username, password)
    if teacher:
        st.session_state.user_role = 'teacher'
        st.session_state.teacher_data = teacher
        st.session_state.is_logged_in = True
        return True, ""
    return False, error or "Incorrect username or password."


def teacher_screen_login():
    c1, c2 = st.columns([4, 1], vertical_alignment='center')

    with c1:
        header_dashboard()

    with c2:
        if st.button("Back", key='loginbackbtn'):
            st.session_state['login_type'] = None
            st.rerun()

    if st.session_state.pop("idle_logout_notice", False):
        st.warning("You were signed out because of inactivity.")

    with st.container(key="loginbox"):
        st.markdown(
            '<div class="page-hero"><h1>Teacher login</h1><p>Accounts are created by the college admin</p></div>',
            unsafe_allow_html=True,
        )
        teacher_username = st.text_input("Username", placeholder='Your username')
        teacher_pass = st.text_input("Password", type='password', placeholder="Your password")

        if st.button('Login', icon=':material/passkey:', shortcut='control+enter', type='primary', width='stretch'):
            with st.spinner("Verifying credentials..."):
                ok, error = login_teacher(teacher_username, teacher_pass)
            if ok:
                st.rerun()
            else:
                st.error(error)

    footer_dashboard()
