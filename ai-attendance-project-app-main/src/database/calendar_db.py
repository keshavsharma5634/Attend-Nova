"""
Attendance log queries used by the subject calendars and card percentages.
Logs are fetched in pages because PostgREST returns at most 1000 rows per request.
"""

import streamlit as st

from src.database.config import supabase

PAGE_SIZE = 1000
LOG_COLUMNS = "subject_id, student_id, timestamp, is_present, status"


def _fetch_all(build_query):
    rows, start = [], 0
    while True:
        page = build_query().range(start, start + PAGE_SIZE - 1).execute().data or []
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
        start += PAGE_SIZE


@st.cache_data(ttl=30, show_spinner=False)
def get_teacher_logs(teacher_id):
    """All attendance logs of all subjects owned by this teacher (light columns only)."""
    return _fetch_all(
        lambda: supabase.table("attendance_logs")
        .select(f"{LOG_COLUMNS}, subjects!inner(teacher_id)")
        .eq("subjects.teacher_id", teacher_id)
        .order("timestamp")
    )


@st.cache_data(ttl=30, show_spinner=False)
def get_student_logs(student_id):
    """All attendance logs of one student (light columns only)."""
    return _fetch_all(
        lambda: supabase.table("attendance_logs")
        .select(LOG_COLUMNS)
        .eq("student_id", student_id)
        .order("timestamp")
    )


@st.cache_data(ttl=60, show_spinner=False)
def get_subject_roster(subject_id):
    """Enrolled students of a subject as a list of {student_id, name, email}."""
    links = supabase.table("subject_students").select("student_id").eq("subject_id", subject_id).execute().data or []
    ids = [row["student_id"] for row in links]
    if not ids:
        return []
    rows = supabase.table("students").select("student_id, name, email").in_("student_id", ids).execute().data or []
    return sorted(rows, key=lambda r: (r.get("name") or "").lower())
