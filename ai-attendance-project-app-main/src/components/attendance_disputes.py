"""
Attendance disputes UI.
  student_dispute_section(...)           shown inside the student's calendar dialog
  teacher_disputes_dialog(...)           teacher reviews pending disputes of a subject
"""

import streamlit as st

from src.database.dispute_db import (
    create_dispute,
    decide_dispute,
    get_pending_disputes_for_teacher,
    get_student_disputes,
)
from src.utils.attendance_calendar import ABSENT, PENDING
from src.utils.time_utils import now_ist

MIN_NOTE_LENGTH = 10
LOOKBACK_DAYS = 30

STATUS_LABELS = {"pending": "🟡 Waiting for teacher", "approved": "🟢 Approved", "rejected": "🔴 Rejected"}


def student_dispute_section(student_id, subject, day_map):
    """day_map: {date: status} for this student and subject."""
    subject_id = subject["subject_id"]
    teacher_id = subject.get("teacher_id")
    today = now_ist().date()

    try:
        existing = get_student_disputes(student_id, subject_id)
    except Exception:
        st.caption("Disputes are not available right now.")
        return

    open_dates = {str(d["attendance_date"]) for d in existing if d["status"] == "pending"}
    disputable = sorted(
        (d for d, s in day_map.items()
         if s in (ABSENT, PENDING) and (today - d).days <= LOOKBACK_DAYS and str(d) not in open_dates),
        reverse=True,
    )

    with st.expander("Marked absent by mistake? Raise a dispute"):
        if not teacher_id:
            st.caption("This subject has no teacher assigned.")
        elif not disputable:
            st.caption(f"No absent days in the last {LOOKBACK_DAYS} days that you can dispute.")
        else:
            chosen = st.selectbox(
                "Day", disputable, format_func=lambda d: d.strftime("%a, %d %B %Y"),
                key=f"disp_day_{subject_id}",
            )
            note = st.text_area(
                "What happened?", max_chars=300, height=80,
                placeholder="For example: I was in class but the camera did not recognise me.",
                key=f"disp_note_{subject_id}",
            )
            if st.button("Send dispute to teacher", key=f"disp_send_{subject_id}", type="primary"):
                if len(note.strip()) < MIN_NOTE_LENGTH:
                    st.error(f"Please write at least {MIN_NOTE_LENGTH} characters.")
                else:
                    try:
                        create_dispute(student_id, subject_id, teacher_id, chosen, note)
                        st.success("Dispute sent. Your teacher will review it.")
                    except Exception as e:
                        if "duplicate" in str(e).lower() or "23505" in str(e):
                            st.warning("You already have an open dispute for that day.")
                        else:
                            st.error(f"Could not send the dispute: {e}")

    if existing:
        st.markdown("**Your disputes**")
        for d in existing[:5]:
            line = f"{STATUS_LABELS.get(d['status'], d['status'])}  |  {d['attendance_date']}"
            if d.get("review_note"):
                line += f"  |  Teacher: {d['review_note']}"
            st.caption(line)


@st.dialog("Attendance Disputes", width="large")
def teacher_disputes_dialog(teacher_id, subject):
    subject_id = subject["subject_id"]
    st.subheader(subject["name"])

    pending = [d for d in get_pending_disputes_for_teacher(teacher_id) if d["subject_id"] == subject_id]
    if not pending:
        st.info("No pending disputes for this subject.")
        return

    for d in pending:
        student_name = (d.get("students") or {}).get("name", "Student")
        with st.container(border=True):
            st.markdown(f"**{student_name}** disputes **{d['attendance_date']}**")
            st.write(d["note"])
            reply = st.text_input("Note to student (optional)", key=f"disp_reply_{d['id']}", max_chars=150)
            approve_col, reject_col = st.columns(2)
            if approve_col.button("Approve: mark present", key=f"disp_ok_{d['id']}", type="primary", width="stretch"):
                decide_dispute(d, True, reply)
                st.toast("Marked present.")
                st.rerun()
            if reject_col.button("Reject", key=f"disp_no_{d['id']}", width="stretch"):
                decide_dispute(d, False, reply)
                st.toast("Dispute rejected.")
                st.rerun()
