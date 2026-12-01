"""
Resolves a student's final attendance status for a session, combining:
  1. The teacher's final checkbox decision (Present / not Present)
  2. Any leave request covering that date

Precedence: checked-present always wins (a student who showed up is
Present even if they also have an approved leave on file). Otherwise
an approved leave wins over a pending one, which wins over a plain
Absent.
"""

from src.database.leave_db import (
    get_approved_leave_for_student_on_date,
    get_pending_leave_for_student_on_date,
)


def resolve_status(student_id, is_checked_present, session_date):
    """
    Returns (status, leave_request_id) where status is one of
    'present' | 'on_leave' | 'pending_verification' | 'absent'
    and leave_request_id is None unless a leave request applies.
    """
    if is_checked_present:
        return "present", None

    approved = get_approved_leave_for_student_on_date(student_id, session_date)
    if approved:
        return "on_leave", approved["id"]

    pending = get_pending_leave_for_student_on_date(student_id, session_date)
    if pending:
        return "pending_verification", pending["id"]

    return "absent", None


def leave_badge_for_student(student_id, session_date):
    """
    Small read-only label to show the teacher context in the attendance
    table, before they confirm. Returns '-' when nothing is on file.
    """
    approved = get_approved_leave_for_student_on_date(student_id, session_date)
    if approved:
        return "🟢 Approved Leave"

    pending = get_pending_leave_for_student_on_date(student_id, session_date)
    if pending:
        return "🟡 Pending Leave"

    return "-"
