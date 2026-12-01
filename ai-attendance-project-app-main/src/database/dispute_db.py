"""
Database functions for attendance disputes.
"""

import html
from datetime import datetime, timedelta

import streamlit as st

from src.database.config import supabase
from src.utils import mailer
from src.utils.time_utils import IST, now_ist_isoformat


def create_dispute(student_id, subject_id, teacher_id, attendance_date, note):
    """Returns the created row. Raises on duplicate open disputes."""
    row = {
        "student_id": student_id,
        "subject_id": subject_id,
        "teacher_id": teacher_id,
        "attendance_date": str(attendance_date),
        "note": note.strip(),
    }
    return supabase.table("attendance_disputes").insert(row).execute().data[0]


def get_student_disputes(student_id, subject_id):
    return (
        supabase.table("attendance_disputes")
        .select("*")
        .eq("student_id", student_id)
        .eq("subject_id", subject_id)
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )


def get_pending_disputes_for_teacher(teacher_id):
    """Pending disputes of this teacher, each with a "students" dict holding the student's name."""
    rows = (
        supabase.table("attendance_disputes")
        .select("*")
        .eq("teacher_id", teacher_id)
        .eq("status", "pending")
        .order("created_at")
        .execute()
        .data
        or []
    )
    if not rows:
        return rows

    student_ids = list({row["student_id"] for row in rows})
    students = (
        supabase.table("students")
        .select("student_id, name")
        .in_("student_id", student_ids)
        .execute()
        .data
        or []
    )
    names = {s["student_id"]: s.get("name") for s in students}
    for row in rows:
        row["students"] = {"name": names.get(row["student_id"]) or "Student"}
    return rows


def _notify_student(dispute, approve, review_note):
    """Emails the student the decision. Never raises: a failed email must not undo the decision."""
    try:
        student = supabase.table("students").select("name, email").eq("student_id", dispute["student_id"]).execute().data
        if not student or not (student[0].get("email") or "").strip():
            return
        subject = supabase.table("subjects").select("name").eq("subject_id", dispute["subject_id"]).execute().data
        subject_name = subject[0]["name"] if subject else "your class"
        verdict = "approved" if approve else "rejected"
        day = html.escape(str(dispute["attendance_date"])[:10])
        note = (review_note or "").strip()
        body = (
            f"<p>Dear {html.escape(student[0].get('name') or 'Student')},</p>"
            f"<p>Your attendance dispute for <b>{html.escape(subject_name)}</b> on <b>{day}</b> was <b>{verdict}</b>."
            f"{' You are now marked present for that day.' if approve else ''}</p>"
            + (f"<p>Note from your teacher: {html.escape(note)}</p>" if note else "")
            + "<p>Regards,<br>Smart Attendance</p>"
        )
        mailer.send_html(student[0]["email"].strip(), f"Attendance dispute {verdict}: {subject_name}", body)
    except Exception:
        pass


def decide_dispute(dispute, approve, review_note=""):
    """
    Approving rewrites that student's attendance logs of that day (IST) to present.
    Rejecting only records the decision.
    """
    if approve:
        day = datetime.fromisoformat(str(dispute["attendance_date"])).replace(tzinfo=IST)
        next_day = day + timedelta(days=1)
        (
            supabase.table("attendance_logs")
            .update({"status": "present", "is_present": True, "leave_request_id": None})
            .eq("student_id", dispute["student_id"])
            .eq("subject_id", dispute["subject_id"])
            .gte("timestamp", day.isoformat())
            .lt("timestamp", next_day.isoformat())
            .execute()
        )

    (
        supabase.table("attendance_disputes")
        .update({
            "status": "approved" if approve else "rejected",
            "review_note": (review_note or "").strip() or None,
            "decided_at": now_ist_isoformat(),
        })
        .eq("id", dispute["id"])
        .eq("status", "pending")
        .execute()
    )
    _notify_student(dispute, approve, review_note)
    st.cache_data.clear()
