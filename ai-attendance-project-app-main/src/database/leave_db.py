"""
Database access layer for the Leave Management & Alerts feature.
Kept separate from db.py so the existing file doesn't grow further —
import from here wherever leave/notification data is needed.
"""

import streamlit as st
from datetime import date

from src.database.config import supabase


# ------------------------------------------------------------------
# Leave requests
# ------------------------------------------------------------------

def create_leave_request(student_id, start_date, end_date, reason=None,
                          document_path=None, document_type=None):
    with st.spinner("📝 Submitting leave request..."):
        data = {
            "student_id": student_id,
            "start_date": str(start_date),
            "end_date": str(end_date),
            "reason": reason,
            "document_path": document_path,
            "document_type": document_type,
        }
        response = supabase.table("leave_requests").insert(data).execute()
    return response.data


def get_leave_requests_for_student(student_id):
    response = (
        supabase.table("leave_requests")
        .select("*")
        .eq("student_id", student_id)
        .order("created_at", desc=True)
        .execute()
    )
    return response.data


def get_pending_leave_requests():
    """All leave requests still awaiting a teacher decision, newest first."""
    response = (
        supabase.table("leave_requests")
        .select("*, students(name, student_id)")
        .eq("status", "pending_verification")
        .order("created_at", desc=True)
        .execute()
    )
    return response.data


def get_approved_leave_for_student_on_date(student_id, on_date):
    """
    Returns the approved leave request covering on_date for this student,
    or None. Used when resolving a student's attendance status.
    """
    response = (
        supabase.table("leave_requests")
        .select("*")
        .eq("student_id", student_id)
        .eq("status", "approved")
        .lte("start_date", str(on_date))
        .gte("end_date", str(on_date))
        .limit(1)
        .execute()
    )
    return response.data[0] if response.data else None


def get_pending_leave_for_student_on_date(student_id, on_date):
    """Same as above but for a still-pending request (used to hold alerts)."""
    response = (
        supabase.table("leave_requests")
        .select("*")
        .eq("student_id", student_id)
        .eq("status", "pending_verification")
        .lte("start_date", str(on_date))
        .gte("end_date", str(on_date))
        .limit(1)
        .execute()
    )
    return response.data[0] if response.data else None


def update_leave_ai_result(leave_request_id, extracted_start_date, extracted_end_date,
                            extracted_reason, signature_detected, name_match,
                            confidence_score, raw_response, auto_approved=False):
    with st.spinner("🤖 Saving AI verification result..."):
        data = {
            "ai_extracted_start_date": str(extracted_start_date) if extracted_start_date else None,
            "ai_extracted_end_date": str(extracted_end_date) if extracted_end_date else None,
            "ai_extracted_reason": extracted_reason,
            "ai_signature_detected": signature_detected,
            "ai_name_match": name_match,
            "ai_confidence_score": confidence_score,
            "ai_raw_response": raw_response,
        }
        if auto_approved:
            data["status"] = "approved"
            data["review_note"] = "Auto-approved by AI verification"

        response = (
            supabase.table("leave_requests")
            .update(data)
            .eq("id", leave_request_id)
            .execute()
        )
    return response.data


def review_leave_request(leave_request_id, teacher_id, decision, note=None):
    """decision must be 'approved' or 'rejected'."""
    if decision not in ("approved", "rejected"):
        raise ValueError("decision must be 'approved' or 'rejected'")

    with st.spinner(f"💾 Marking leave as {decision}..."):
        data = {
            "status": decision,
            "reviewed_by": teacher_id,
            "reviewed_at": "now()",
            "review_note": note,
        }
        response = (
            supabase.table("leave_requests")
            .update(data)
            .eq("id", leave_request_id)
            .execute()
        )
    st.cache_data.clear()
    return response.data


def sync_attendance_status_for_leave(leave_request):
    """
    After a leave is approved/rejected, flip any existing attendance_logs
    rows for this student inside the date range so records already saved
    (e.g. an Absent marked before the leave was approved) reflect the
    decision. Only touches rows that are currently 'absent' or
    'pending_verification' — never overwrites 'present'.
    """
    student_id = leave_request["student_id"]
    new_status = "on_leave" if leave_request["status"] == "approved" else "absent"

    with st.spinner("🔄 Syncing attendance records with leave decision..."):
        response = (
            supabase.table("attendance_logs")
            .update({"status": new_status, "leave_request_id": leave_request["id"]})
            .eq("student_id", student_id)
            .gte("timestamp", f"{leave_request['start_date']}T00:00:00")
            .lte("timestamp", f"{leave_request['end_date']}T23:59:59")
            .in_("status", ["absent", "pending_verification"])
            .execute()
        )
    st.cache_data.clear()
    return response.data


# ------------------------------------------------------------------
# Notification log
# ------------------------------------------------------------------

def log_notification(student_id, channel, status, recipient=None, template_key=None,
                      message_body=None, attendance_log_id=None, leave_request_id=None,
                      error_message=None):
    """
    Records an alert attempt. The unique constraint on
    (attendance_log_id, channel) means calling this twice for the same
    log+channel raises — catch that as "already sent", not a real error.
    """
    data = {
        "student_id": student_id,
        "channel": channel,
        "status": status,
        "recipient": recipient,
        "template_key": template_key,
        "message_body": message_body,
        "attendance_log_id": attendance_log_id,
        "leave_request_id": leave_request_id,
        "error_message": error_message,
    }
    response = supabase.table("notification_log").insert(data).execute()
    return response.data


def was_already_notified(attendance_log_id, channel):
    if not attendance_log_id:
        return False
    response = (
        supabase.table("notification_log")
        .select("id")
        .eq("attendance_log_id", attendance_log_id)
        .eq("channel", channel)
        .execute()
    )
    return len(response.data) > 0


def get_notification_template(template_key):
    response = (
        supabase.table("notification_templates")
        .select("*")
        .eq("template_key", template_key)
        .eq("is_active", True)
        .limit(1)
        .execute()
    )
    return response.data[0] if response.data else None


def get_teacher_contact(teacher_id):
    """Returns {teacher_id, name, email} for a teacher, or None."""
    response = (
        supabase.table("teachers")
        .select("teacher_id, name, email")
        .eq("teacher_id", teacher_id)
        .execute()
    )
    return response.data[0] if response.data else None


def has_overlapping_leave(student_id, subject_id, start_date, end_date):
    """
    True if the student already has a pending or approved leave request
    for this subject that overlaps the given date range.
    """
    response = (
        supabase.table("leave_requests")
        .select("id")
        .eq("student_id", student_id)
        .eq("subject_id", subject_id)
        .in_("status", ["pending_verification", "approved"])
        .lte("start_date", str(end_date))
        .gte("end_date", str(start_date))
        .limit(1)
        .execute()
    )
    return len(response.data) > 0


def create_leave_application(student_id, subject_id, teacher_id, start_date, end_date,
                              reason, application_ref, application_pdf_path,
                              document_path=None, document_type=None):
    """
    Inserts a new pending leave request addressed to one teacher.
    requested_* keep the dates the student asked for, because the teacher
    may later approve a shorter range (start_date / end_date are what the
    attendance logic reads).
    """
    data = {
        "student_id": student_id,
        "subject_id": subject_id,
        "teacher_id": teacher_id,
        "start_date": str(start_date),
        "end_date": str(end_date),
        "requested_start_date": str(start_date),
        "requested_end_date": str(end_date),
        "reason": reason,
        "application_ref": application_ref,
        "application_pdf_path": application_pdf_path,
        "document_path": document_path,
        "document_type": document_type,
        "status": "pending_verification",
    }
    response = supabase.table("leave_requests").insert(data).execute()
    return response.data[0] if response.data else None


def get_student_leave_history(student_id, limit=10):
    """The student's most recent leave requests, with the subject name."""
    response = (
        supabase.table("leave_requests")
        .select("*, subjects(name, subject_code)")
        .eq("student_id", student_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return response.data



def count_pending_leaves_for_teacher(teacher_id):
    """Number of leave requests waiting for this teacher (0 on any error)."""
    try:
        response = (
            supabase.table("leave_requests")
            .select("id", count="exact")
            .eq("teacher_id", teacher_id)
            .eq("status", "pending_verification")
            .execute()
        )
        return response.count or 0
    except Exception:
        return 0


def get_leaves_for_teacher(teacher_id, pending_only=True, limit=50):
    """
    Leave requests addressed to this teacher, newest first, with the
    student and subject details attached.
    """
    query = (
        supabase.table("leave_requests")
        .select("*, students(student_id, name, email), subjects(name, subject_code)")
        .eq("teacher_id", teacher_id)
    )
    if pending_only:
        query = query.eq("status", "pending_verification")
    else:
        query = query.in_("status", ["approved", "rejected"])

    response = query.order("created_at", desc=True).limit(limit).execute()
    return response.data


def decide_leave_request(leave_id, teacher_id, granted, approved_start=None,
                          approved_end=None, note=None, stamped_pdf_path=None):
    """
    Records the teacher's decision. Only a request that is still pending
    can be decided, so a double click or a second teacher session cannot
    overwrite an earlier decision.

    When granted, start_date / end_date are replaced with the dates the
    teacher approved (requested_* keep the original request).
    Returns the updated row, or None if it was already decided.
    """
    from src.utils.time_utils import now_ist_isoformat

    data = {
        "status": "approved" if granted else "rejected",
        "reviewed_by": teacher_id,
        "reviewed_at": now_ist_isoformat(),
        "review_note": note or None,
        "stamped_pdf_path": stamped_pdf_path,
    }
    if granted and approved_start and approved_end:
        data["start_date"] = str(approved_start)
        data["end_date"] = str(approved_end)

    response = (
        supabase.table("leave_requests")
        .update(data)
        .eq("id", leave_id)
        .eq("status", "pending_verification")
        .execute()
    )
    return response.data[0] if response.data else None


def release_pending_attendance_for_leave(leave_request_id):
    """
    Attendance rows saved while this request was still pending carry the
    status 'pending_verification'. Once the teacher decides, put them back
    to 'absent'; the sync step then turns the approved dates into 'on_leave'.
    """
    response = (
        supabase.table("attendance_logs")
        .update({"status": "absent", "leave_request_id": None})
        .eq("leave_request_id", leave_request_id)
        .eq("status", "pending_verification")
        .execute()
    )
    return response.data


def get_teacher_signature_path(teacher_id):
    response = (
        supabase.table("teachers")
        .select("signature_path")
        .eq("teacher_id", teacher_id)
        .execute()
    )
    return response.data[0].get("signature_path") if response.data else None


def set_teacher_signature_path(teacher_id, signature_path):
    response = (
        supabase.table("teachers")
        .update({"signature_path": signature_path})
        .eq("teacher_id", teacher_id)
        .execute()
    )
    return response.data

def save_ai_review(leave_id, summary, flags, score):
    """Stores the AI's neutral summary, concerns and quality score for a request."""
    response = (
        supabase.table("leave_requests")
        .update({
            "ai_summary": summary,
            "ai_flags": flags,
            "ai_confidence_score": score,
        })
        .eq("id", leave_id)
        .execute()
    )
    return response.data