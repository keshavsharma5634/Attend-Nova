"""Teacher's Attendance Records tab: filter by subject and day, week or month, with names."""

import pandas as pd
import streamlit as st

from src.components.dashboard_layout import stat_tiles
from src.components.table_ui import render_table
from src.database.calendar_db import get_teacher_logs
from src.database.db import get_students_by_ids, get_teacher_subjects
from src.utils import records_logic as rl
from src.utils.export_utils import export_buttons
from src.utils.attendance_calendar import ABSENT, ON_LEAVE, PENDING, PRESENT, LOW_ATTENDANCE_PERCENT
from src.utils.time_utils import now_ist

VIEWS = ["Day", "Week", "Month"]


@st.cache_data(ttl=60, show_spinner=False)
def _student_names(student_ids):
    return {row["student_id"]: row["name"] for row in get_students_by_ids(list(student_ids))}


def _name_list(ids, names, empty_text):
    if not ids:
        st.caption(empty_text)
        return
    lines = "\n".join(f"- {names.get(i, f'Student {i}')}" for i in ids)
    if len(ids) > 12:
        with st.container(height=300, border=False):
            st.markdown(lines)
    else:
        st.markdown(lines)


def _render_session(session, names):
    with st.container(border=True):
        st.markdown(f"**{session['subject']}**  ·  {session['start'].strftime('%I:%M %p')}")
        present, absent = session[PRESENT], session[ABSENT] + session[PENDING]
        left, right = st.columns(2)
        with left:
            st.markdown(f":green[**Present ({len(present)})**]")
            _name_list(present, names, "Nobody was present.")
        with right:
            st.markdown(f":red[**Absent ({len(absent)})**]")
            _name_list(absent, names, "Nobody was absent.")
        if session[ON_LEAVE]:
            st.markdown(f":orange[**On leave ({len(session[ON_LEAVE])})**]")
            _name_list(session[ON_LEAVE], names, "")


@st.dialog("Attendance details", width="large")
def _details_dialog(day_row, names):
    st.markdown(f"### {day_row['weekday']}, {day_row['date'].strftime('%d %b %Y')}")
    if not day_row["sessions"]:
        st.info("No attendance was taken on this day.")
        return
    for session in day_row["sessions"]:
        _render_session(session, names)


def _pick_period(kind):
    """Returns the anchor date chosen by the teacher for the selected view."""
    today = now_ist().date()
    if kind == "Day":
        return st.date_input("Date", value=today, max_value=today, key="rec_day")

    first_day_this_month = today.replace(day=1)
    if kind == "Week":
        choice = st.selectbox("Which week", ["This week", "Last week", "Choose a date"], key="rec_week_choice")
        if choice == "This week":
            return today
        if choice == "Last week":
            return today.fromordinal(today.toordinal() - 7)
        return st.date_input("Any date in that week", value=today, max_value=today, key="rec_week_date")

    choice = st.selectbox("Which month", ["This month", "Last month", "Choose a date"], key="rec_month_choice")
    if choice == "This month":
        return today
    if choice == "Last month":
        return first_day_this_month.fromordinal(first_day_this_month.toordinal() - 1)
    return st.date_input("Any date in that month", value=today, max_value=today, key="rec_month_date")


def teacher_tab_attendance_records():
    teacher_id = st.session_state.teacher_data["teacher_id"]
    st.header("Attendance Records")

    subjects = get_teacher_subjects(teacher_id) or []
    if not subjects:
        st.info("You have no subjects yet.")
        return
    subject_names = {s["subject_id"]: f"{s['name']} ({s['subject_code']})" for s in subjects}

    with st.spinner("Loading attendance records..."):
        logs = get_teacher_logs(teacher_id)
    if not logs:
        st.info("No attendance has been taken yet.")
        return

    f1, f2, f3 = st.columns([1.6, 1, 1.4], vertical_alignment="bottom")
    with f1:
        options = ["All my subjects"] + list(subject_names.values())
        chosen = st.selectbox("Subject", options, key="rec_subject")
    with f2:
        kind = st.radio("View", VIEWS, horizontal=True, key="rec_view")
    with f3:
        anchor = _pick_period(kind)

    subject_id = None
    if chosen != "All my subjects":
        subject_id = next(sid for sid, label in subject_names.items() if label == chosen)

    sessions = rl.build_sessions(logs, subject_names)
    start, end = rl.period_range(kind, anchor)
    in_period = rl.sessions_in(sessions, start, end, subject_id)

    names = _student_names(tuple(sorted({sid for s in in_period for key in (PRESENT, ABSENT, ON_LEAVE, PENDING) for sid in s[key]})))

    label = start.strftime("%d %b %Y") if start == end else f"{start.strftime('%d %b')} to {end.strftime('%d %b %Y')}"
    st.subheader(label)

    if not in_period:
        st.info("No attendance was taken in this period.")
        return

    totals = rl.period_totals(in_period)
    percent_text = "-" if totals["percent"] is None else f"{totals['percent']}%"
    stat_tiles([
        {"icon": "📚", "label": "Classes taken", "value": totals["classes"]},
        {"icon": "✅", "label": "Present marks", "value": totals["present"]},
        {"icon": "❌", "label": "Absent marks", "value": totals["absent"], "color": "var(--an-bad)" if totals["absent"] else None},
        {"icon": "📊", "label": "Average attendance", "value": percent_text,
         "color": "var(--an-good)" if (totals["percent"] or 0) >= LOW_ATTENDANCE_PERCENT else "var(--an-bad)"},
    ])
    st.space()

    export_frame = pd.DataFrame(rl.flat_rows(in_period, names))
    export_buttons(export_frame, f"attendance_{start}_{end}", "Attendance records", "rec_export", subtitle=f"{chosen}  |  {label}")

    if kind == "Day":
        for session in sorted(in_period, key=lambda s: s["start"]):
            _render_session(session, names)
        return

    by_day, by_student = st.tabs(["By day", "By student"])

    with by_day:
        rows = rl.day_summaries(in_period, start, end, include_empty=(kind == "Week"))
        header = st.columns([2.2, 1, 1, 1, 1, 1.6])
        for col, text in zip(header, ["Day", "Classes", "Present", "Absent", "%", ""]):
            col.caption(text)
        for row in rows:
            cols = st.columns([2.2, 1, 1, 1, 1, 1.6], vertical_alignment="center")
            cols[0].markdown(f"**{row['weekday'][:3]}**  {row['date'].strftime('%d %b')}")
            cols[1].write(row["classes"] or "-")
            cols[2].write(row["present"] if row["classes"] else "-")
            cols[3].write(row["absent"] if row["classes"] else "-")
            cols[4].write("-" if row["percent"] is None else f"{row['percent']}%")
            if row["classes"] and cols[5].button("View details", key=f"rec_view_{row['date']}_{subject_id}", width="stretch"):
                _details_dialog(row, names)

    with by_student:
        summary = rl.student_summaries(in_period, names)
        frame = pd.DataFrame([{
            "Student": r["name"], "Present": r["present"], "Absent": r["absent"], "On leave": r["on_leave"],
            "Attendance %": "-" if r["percent"] is None else r["percent"],
        } for r in summary])
        render_table(frame, percent_column="Attendance %", percent_limit=LOW_ATTENDANCE_PERCENT)
