"""
Calendar dialogs opened from a subject card (student and teacher views).
"""

import calendar

import streamlit as st

from src.components.attendance_disputes import student_dispute_section
from src.database.calendar_db import get_student_logs, get_teacher_logs
from src.utils.attendance_calendar import (
    bunk_forecast,
    month_shift,
    parse_log_date,
    percent_color,
    student_calendar_html,
    student_day_map,
    student_percentage,
    student_summary,
    subject_average_percentage,
    teacher_calendar_html,
    teacher_day_map,
)
from src.utils.time_utils import now_ist


def _month_state(key):
    if key not in st.session_state:
        today = now_ist().date()
        st.session_state[key] = (today.year, today.month)
    return st.session_state[key]


def _shift(key, delta):
    year, month = st.session_state[key]
    st.session_state[key] = month_shift(year, month, delta)


def _navigation(key):
    year, month = _month_state(key)
    left, middle, right = st.columns([1, 3, 1])
    left.button("◀", key=f"{key}_prev", on_click=_shift, args=(key, -1), width="stretch")
    middle.markdown(
        f"<h4 style='text-align:center;margin:0;padding-top:6px'>{calendar.month_name[month]} {year}</h4>",
        unsafe_allow_html=True,
    )
    right.button("▶", key=f"{key}_next", on_click=_shift, args=(key, 1), width="stretch")
    return year, month


def _percent_text(value):
    return "No classes yet" if value is None else f"{value}%"


@st.dialog("Attendance Calendar", width="large")
def student_subject_calendar_dialog(student_id, subject):
    subject_id = subject["subject_id"]
    logs = [l for l in get_student_logs(student_id) if l["subject_id"] == subject_id]
    day_map = student_day_map(logs)
    percent, sessions, attended = student_percentage(logs)

    st.subheader(subject["name"])
    st.markdown(
        f"Attendance: <b style='color:{percent_color(percent)}'>{_percent_text(percent)}</b> "
        f"&nbsp;|&nbsp; {attended} attended of {sessions} classes",
        unsafe_allow_html=True,
    )
    forecast = bunk_forecast(attended, sessions, student_summary(logs)[2])
    if forecast:
        st.markdown(f'<div class="an-note">💡 <span>{forecast}</span></div>', unsafe_allow_html=True)
    year, month = _navigation(f"cal_{student_id}_{subject_id}")
    st.html(student_calendar_html(year, month, day_map))
    student_dispute_section(student_id, subject, day_map)


@st.dialog("Attendance Calendar", width="large")
def teacher_subject_calendar_dialog(teacher_id, subject):
    subject_id = subject["subject_id"]
    logs = [l for l in get_teacher_logs(teacher_id) if l["subject_id"] == subject_id]
    day_map = teacher_day_map(logs)
    percent, sessions = subject_average_percentage(logs)

    start_date = None
    if subject.get("created_at"):
        try:
            start_date = parse_log_date(subject["created_at"])
        except Exception:
            start_date = None
    if start_date is None and day_map:
        start_date = min(day_map)

    st.subheader(subject["name"])
    st.markdown(
        f"Class average: <b style='color:{percent_color(percent)}'>{_percent_text(percent)}</b> "
        f"&nbsp;|&nbsp; attendance taken on {sessions} days",
        unsafe_allow_html=True,
    )
    year, month = _navigation(f"cal_t_{teacher_id}_{subject_id}")
    st.html(teacher_calendar_html(year, month, day_map, start_date))
