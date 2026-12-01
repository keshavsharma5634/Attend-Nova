"""
Attendance roll call. The teacher opens Take Attendance and sees the enrolled students of the chosen
subject straight away, like a paper register. Face and voice attendance only tick the students they
recognise in this same list, and the teacher confirms and saves.
"""
import html
import time

import streamlit as st

from src.database.config import supabase
from src.database.db import create_attendance, get_students_by_ids, get_subject_name
from src.utils.attendance_status import resolve_status
from src.utils.notifier import send_absence_alerts
from src.utils.parallel import result_or, run_parallel
from src.utils.time_utils import date_from_timestamp_str, now_ist_isoformat

DUPLICATE_WINDOW_SECONDS = 180


def _key(subject_id, student_id):
    return f"roll_{subject_id}_{student_id}"


def _late_key(subject_id, student_id):
    return f"roll_late_{subject_id}_{student_id}"


def _minutes_since_start(subject_id):
    """Minutes since today's class of this subject started (at least 1), or 0 when no class time is known."""
    try:
        from src.database.schedule_db import list_slots
        from src.utils import timetable as tt
        from src.utils.time_utils import now_ist
        now = now_ist()
        slots = tt.slots_on(list_slots((subject_id,)), now.weekday())
        started = [tt.minutes(s["start_time"]) for s in slots if tt.minutes(s["start_time"]) <= now.hour * 60 + now.minute]
        return max(1, now.hour * 60 + now.minute - max(started)) if started else 0
    except Exception:
        return 0


@st.cache_data(ttl=60, show_spinner=False)
def enrolled_students(subject_id):
    """Enrolled students of a subject as [{id, name, enrollment}], by name. Light columns only."""
    rows = (
        supabase.table("subject_students")
        .select("student_id, students(student_id, name, enrollment_no)")
        .eq("subject_id", subject_id)
        .execute()
        .data
        or []
    )
    students = [
        {"id": r["students"]["student_id"], "name": r["students"].get("name") or "", "enrollment": r["students"].get("enrollment_no") or ""}
        for r in rows if r.get("students")
    ]
    return sorted(students, key=lambda s: s["name"].lower())


def apply_detected(subject_id, detected):
    """Ticks the students recognised by face or voice. detected: {student_id: 'Photo 1, Photo 2' or 'Voice'}. Returns how many were ticked."""
    sources = st.session_state.setdefault(f"roll_src_{subject_id}", {})
    ticked = 0
    for student in enrolled_students(subject_id):
        if student["id"] in detected:
            st.session_state[_key(subject_id, student["id"])] = True
            sources[student["id"]] = detected[student["id"]]
            ticked += 1
    return ticked


def attendance_result_dialog(df, logs):
    """Kept under the old name so the voice flow keeps working: ticks the present students in the roll call."""
    if not logs:
        return
    subject_id = logs[0]["subject_id"]
    detected = {int(row["ID"]): str(row.get("Source", "")) for _, row in df.iterrows() if "Present" in str(row.get("Status", ""))}
    apply_detected(subject_id, detected)
    st.rerun()


show_attendance_result = attendance_result_dialog


def _set_all(subject_id, students, value):
    for student in students:
        st.session_state[_key(subject_id, student["id"])] = value
    if not value:
        st.session_state[f"roll_src_{subject_id}"] = {}


def _clear_roll(subject_id, students):
    for student in students:
        st.session_state.pop(_key(subject_id, student["id"]), None)
        st.session_state.pop(_late_key(subject_id, student["id"]), None)
    st.session_state.pop(f"roll_src_{subject_id}", None)


def _save(subject_id, students, send_alerts):
    timestamp = now_ist_isoformat()
    session_date = date_from_timestamp_str(timestamp)
    logs = [
        {
            "student_id": s["id"],
            "subject_id": subject_id,
            "timestamp": timestamp,
            "is_present": bool(st.session_state.get(_key(subject_id, s["id"]), False)),
        }
        for s in students
    ]

    # Leave lookups are one database call per absent student, so run them side by side.
    absent = [log for log in logs if not log["is_present"]]
    results = run_parallel(*[(lambda sid=log["student_id"]: resolve_status(sid, False, session_date)) for log in absent])
    for log, future in zip(absent, results):
        log["status"], log["leave_request_id"] = result_or(future, ("absent", None))
    late_minutes = _minutes_since_start(subject_id)
    for log in logs:
        if log["is_present"]:
            log["status"], log["leave_request_id"] = "present", None
            if st.session_state.get(_late_key(subject_id, log["student_id"])):
                log["late_minutes"] = late_minutes   # only sent for late students, so saving works before the migration

    with st.spinner("Saving attendance..."):
        create_attendance(logs)

    if send_alerts:
        absent_ids = [log["student_id"] for log in logs if log["status"] == "absent"]
        if absent_ids:
            try:
                with st.spinner("Sending absence emails..."):
                    result = send_absence_alerts(get_students_by_ids(absent_ids), session_date, get_subject_name(subject_id))
                st.toast(f"Emails sent: {len(result['sent'])}, failed: {len(result['failed'])}, no email on file: {len(result['skipped'])}")
                if result["failed"]:
                    st.session_state["email_errors"] = result["failed"]
            except Exception as exc:
                st.toast(f"Attendance saved, but sending emails failed: {exc}")
    st.cache_data.clear()
    st.session_state[f"roll_saved_{subject_id}"] = time.time()
    _clear_roll(subject_id, students)
    st.session_state["attendance_images"] = []
    st.toast("Attendance taken successfully!")


def show_email_errors():
    errors = st.session_state.get("email_errors")
    if not errors:
        return
    with st.container(border=True):
        st.warning("Some absence emails could not be sent. The attendance itself is saved.")
        for name, error in errors:
            st.caption(f"{name}: {error}")
        if st.button("Dismiss", key="email_errors_dismiss"):
            st.session_state.pop("email_errors", None)
            st.rerun()


def attendance_roll(subject_id, blocked=False):
    students = enrolled_students(subject_id)
    if not students:
        st.info("No students are enrolled in this subject yet.")
        return
    _roll_body(subject_id, students, blocked)


@st.fragment
def _roll_body(subject_id, students, blocked):
    sources = st.session_state.get(f"roll_src_{subject_id}", {})
    present = sum(1 for s in students if st.session_state.get(_key(subject_id, s["id"])))

    c1, c2, c3 = st.columns(3)
    c1.metric("Students", len(students))
    c2.metric("Present", present)
    c3.metric("Absent", len(students) - present)

    f1, f2, f3 = st.columns([3, 1, 1], vertical_alignment="bottom")
    search = f1.text_input("Search student", key=f"roll_search_{subject_id}", placeholder="Type a name")
    f2.button("Mark all present", width="stretch", on_click=_set_all, args=(subject_id, students, True), key=f"roll_all_p_{subject_id}", disabled=blocked)
    f3.button("Mark all absent", width="stretch", on_click=_set_all, args=(subject_id, students, False), key=f"roll_all_a_{subject_id}", disabled=blocked)

    st.caption("Tick the students who are present, and tick Late for those who came after the class started. Students found by face or voice are ticked for you. Absent students with an approved leave are saved as 'on leave'.")

    with st.container(key="reviewlist"):
        for s in students:
            if search and search.lower() not in s["name"].lower():
                continue
            on = bool(st.session_state.get(_key(subject_id, s["id"])))
            a, b, c, late, d = st.columns([0.6, 2.8, 1.8, 1.1, 1.3], vertical_alignment="center")
            a.checkbox("Present", key=_key(subject_id, s["id"]), label_visibility="collapsed", disabled=blocked)
            b.markdown(f'<span class="an-rv-name">{html.escape(s["name"])}</span>', unsafe_allow_html=True)
            c.markdown(f'<span class="an-rv-meta">{html.escape(sources.get(s["id"]) or s["enrollment"] or "")}</span>', unsafe_allow_html=True)
            late.checkbox("Late", key=_late_key(subject_id, s["id"]), disabled=blocked or not on)
            is_late = on and bool(st.session_state.get(_late_key(subject_id, s["id"])))
            d.markdown(f'<span class="an-pill an-pill-{"warn" if is_late else "ok" if on else "bad"}">{"Late" if is_late else "Present" if on else "Absent"}</span>', unsafe_allow_html=True)

    send_alerts = st.checkbox(
        "Email absent students after saving",
        value=False,
        key="send_absence_alerts_checkbox",
        help="Students on leave or with a pending leave request are not emailed.",
    )

    recent = time.time() - st.session_state.get(f"roll_saved_{subject_id}", 0) < DUPLICATE_WINDOW_SECONDS
    second_class = True
    if recent:
        second_class = st.checkbox("I already saved this subject a moment ago. Save again as a second class", key=f"roll_again_{subject_id}")

    b1, b2 = st.columns(2)
    if b1.button("Clear ticks", width="stretch", key=f"roll_clear_{subject_id}", disabled=blocked):
        _clear_roll(subject_id, students)
        st.rerun()
    if b2.button("Confirm & Save", width="stretch", type="primary", key=f"roll_save_{subject_id}", disabled=blocked or not second_class):
        try:
            _save(subject_id, students, send_alerts)
            st.rerun()
        except Exception as exc:
            if "uq_attendance_log_entry" in str(exc) or "duplicate key" in str(exc).lower():
                st.error("Attendance for this session is already saved. Please refresh the page.")
            else:
                st.error(f"Saving failed: {exc}")
