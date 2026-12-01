"""
Student-side leave UI:
  - leave_application_dialog(student_data): the "Apply for Leave" form
  - leave_history_section(student_id):      the student's recent requests

AI is optional. If it is not configured or unavailable, the form still
works with a plain template, and the teacher still gets a rule-based summary.
"""

import uuid
from datetime import timedelta

import streamlit as st

from src.database.db import get_student_subjects
from src.database.leave_db import (
    create_leave_application,
    get_student_leave_history,
    get_teacher_contact,
    has_overlapping_leave,
    save_ai_review,
)
from src.utils.ai_client import AIUnavailableError, ai_is_configured
from src.utils.ai_leave import (
    QUALITY_SCORES,
    draft_leave_application,
    review_leave_application,
)
from src.utils.leave_notifier import send_new_leave_request_email
from src.utils.leave_storage import (
    ALLOWED_PROOF_TYPES,
    MAX_UPLOAD_BYTES,
    file_extension,
    get_signed_url,
    safe_filename,
    upload_bytes,
)
from src.utils.pdf_utils import build_leave_application_pdf
from src.utils.time_utils import now_ist

MAX_BACKDATE_DAYS = 2   # a student may apply for leave up to 2 days in the past
MIN_REASON_LENGTH = 15
DRAFT_KEY = "leave_draft_text"
FORM_KEYS = ("leave_start_date", "leave_end_date", "leave_reason", DRAFT_KEY, "leave_proof")

STATUS_LABELS = {
    "pending_verification": "🟡 Pending review",
    "approved": "🟢 Approved",
    "rejected": "🔴 Rejected",
}


def compose_application_body(subject_name, start_date, end_date, reason):
    """
    Plain body used when the student does not use the AI draft. The letter
    heading, salutation and signature are added by the PDF builder.
    """
    if start_date == end_date:
        period = f"on {start_date.strftime('%d %B %Y')}"
    else:
        period = f"from {start_date.strftime('%d %B %Y')} to {end_date.strftime('%d %B %Y')}"

    return (
        f"I am writing to request leave {period} for the subject {subject_name}. "
        f"The reason for my leave is: {reason.strip()}\n"
        "I kindly request you to grant me leave for this period. "
        "I will make sure to catch up on any work I miss."
    )


def _clear_form_state():
    for key in FORM_KEYS:
        st.session_state.pop(key, None)


@st.dialog("Apply for Leave", width="large")
def leave_application_dialog(student_data):
    student_id = student_data["student_id"]
    student_name = student_data["name"]

    enrolled = get_student_subjects(student_id)
    if not enrolled:
        st.info("You are not enrolled in any subject yet.")
        return

    options = {
        f"{node['subjects']['name']} - {node['subjects']['subject_code']}": node["subjects"]
        for node in enrolled
    }
    selected_label = st.selectbox(
        "Subject (your application goes to this subject's teacher)",
        options=list(options.keys()),
    )
    subject = options[selected_label]

    today = now_ist().date()
    earliest = today - timedelta(days=MAX_BACKDATE_DAYS)

    date_col1, date_col2 = st.columns(2)
    with date_col1:
        start_date = st.date_input("From", value=today, min_value=earliest, key="leave_start_date")
    with date_col2:
        end_date = st.date_input("To", value=today, min_value=earliest, key="leave_end_date")

    reason = st.text_area(
        "Reason for leave (write in your own words)",
        max_chars=800,
        height=110,
        placeholder="For example: mujhe bukhar hai aur doctor ne 3 din rest bola hai.",
        key="leave_reason",
    )

    # ─── Optional AI drafting ───
    if ai_is_configured():
        st.caption(
            "The AI can turn your words into a formal application. Only your reason and the "
            "dates are sent to Google Gemini, never your name, ID or proof. "
            "Please do not write ID numbers or phone numbers in the reason."
        )
        if st.button("✨ Write my application with AI", key="leave_ai_draft_btn"):
            if len((reason or "").strip()) < MIN_REASON_LENGTH:
                st.error(f"Please describe your reason in at least {MIN_REASON_LENGTH} characters first.")
            elif end_date < start_date:
                st.error("The 'To' date cannot be before the 'From' date.")
            else:
                try:
                    with st.spinner("Writing your application..."):
                        st.session_state[DRAFT_KEY] = draft_leave_application(reason, start_date, end_date)
                except AIUnavailableError as e:
                    st.error(str(e))
                    st.caption("You can still submit without AI.")

        if DRAFT_KEY in st.session_state:
            st.text_area(
                "Your application (you can edit it before sending)",
                key=DRAFT_KEY,
                height=150,
                max_chars=1200,
            )
            st.caption(
                "This text is placed inside a formal letter (date, To, Subject, "
                "'Respected Sir/Madam' and your signature). "
                "If you change your reason above, click the AI button again to refresh it."
            )

    proof = st.file_uploader(
        "Supporting proof (optional): PDF, JPG or PNG, max 5 MB",
        type=list(ALLOWED_PROOF_TYPES.keys()),
        key="leave_proof",
    )

    st.caption(
        "Your application is converted to a PDF and sent to the teacher. "
        "You will get an email when the teacher decides."
    )

    if not st.button("Submit application", type="primary", use_container_width=True, key="leave_submit_btn"):
        return

    # ─── Validation ───
    if end_date < start_date:
        st.error("The 'To' date cannot be before the 'From' date.")
        return
    if len((reason or "").strip()) < MIN_REASON_LENGTH:
        st.error(f"Please describe your reason in at least {MIN_REASON_LENGTH} characters.")
        return
    if not subject.get("teacher_id"):
        st.error("This subject has no teacher assigned, so the application cannot be sent.")
        return

    proof_bytes = None
    if proof is not None:
        proof_bytes = proof.getvalue()
        if len(proof_bytes) > MAX_UPLOAD_BYTES:
            st.error("The proof file is larger than 5 MB.")
            return
        if file_extension(proof.name) not in ALLOWED_PROOF_TYPES:
            st.error("Proof must be a PDF, JPG or PNG file.")
            return

    try:
        if has_overlapping_leave(student_id, subject["subject_id"], start_date, end_date):
            st.warning("You already have a pending or approved leave for these dates in this subject.")
            return

        teacher = get_teacher_contact(subject["teacher_id"]) or {}
        teacher_name = teacher.get("name") or "Teacher"

        reference = uuid.uuid4().hex[:8].upper()
        folder = f"leave/{student_id}/{reference}"

        draft_text = (st.session_state.get(DRAFT_KEY) or "").strip()
        body = draft_text or compose_application_body(subject["name"], start_date, end_date, reason)

        with st.spinner("Preparing and sending your application..."):
            pdf_bytes = build_leave_application_pdf(
                student_name=student_name,
                student_id=student_id,
                teacher_name=teacher_name,
                subject_name=subject["name"],
                from_date=start_date,
                to_date=end_date,
                reason_text=body,
                application_id=reference,
                proof_filename=proof.name if proof is not None else None,
            )

            application_path = upload_bytes(
                f"{folder}/application.pdf", pdf_bytes, "application/pdf"
            )

            proof_path, proof_type = None, None
            if proof_bytes is not None:
                extension = file_extension(proof.name)
                proof_path = upload_bytes(
                    f"{folder}/proof_{safe_filename(proof.name)}",
                    proof_bytes,
                    ALLOWED_PROOF_TYPES[extension],
                )
                proof_type = extension

            created = create_leave_application(
                student_id=student_id,
                subject_id=subject["subject_id"],
                teacher_id=subject["teacher_id"],
                start_date=start_date,
                end_date=end_date,
                reason=reason.strip(),
                application_ref=reference,
                application_pdf_path=application_path,
                document_path=proof_path,
                document_type=proof_type,
            )

            # ─── AI review for the teacher (reads the application text only, never the proof) ───
            if created and ai_is_configured():
                try:
                    review = review_leave_application(
                        body, start_date, end_date, has_proof=proof_bytes is not None
                    )
                    save_ai_review(
                        created["id"],
                        review["summary"],
                        review["flags"],
                        QUALITY_SCORES[review["reason_quality"]],
                    )
                except Exception:
                    pass  # The teacher still sees the rule-based summary.

            email_ok, _ = send_new_leave_request_email(
                teacher.get("email"), teacher_name, student_name,
                subject["name"], start_date, end_date,
            )
    except Exception as e:
        st.error(f"Could not submit your application: {e}")
        return

    _clear_form_state()
    if email_ok:
        st.toast("Leave application sent to your teacher!")
    else:
        st.toast("Application saved. The teacher will see it on their dashboard.")
    st.rerun()


def leave_history_section(student_id):
    """Shows the student's most recent leave requests and their status."""
    st.subheader("Your Leave Applications")

    try:
        requests_list = get_student_leave_history(student_id)
    except Exception:
        st.caption("Could not load your leave applications right now.")
        return

    if not requests_list:
        st.caption("You have not applied for any leave yet.")
        return

    for req in requests_list:
        status_label = STATUS_LABELS.get(req.get("status"), str(req.get("status")))
        subject_info = req.get("subjects") or {}
        start = req.get("requested_start_date") or req.get("start_date")
        end = req.get("requested_end_date") or req.get("end_date")
        period = str(start) if start == end else f"{start} to {end}"

        with st.expander(f"{status_label}  |  {subject_info.get('name', 'Subject')}  |  {period}"):
            st.write(f"**Reason:** {req.get('reason') or '-'}")

            if req.get("status") == "approved":
                approved_start, approved_end = req.get("start_date"), req.get("end_date")
                approved_period = (
                    str(approved_start) if approved_start == approved_end
                    else f"{approved_start} to {approved_end}"
                )
                st.write(f"**Approved period:** {approved_period}")

            if req.get("review_note"):
                st.write(f"**Teacher's note:** {req['review_note']}")

            pdf_path = req.get("stamped_pdf_path") or req.get("application_pdf_path")
            if pdf_path:
                url = get_signed_url(pdf_path)
                if url:
                    st.link_button("Open application PDF", url)
