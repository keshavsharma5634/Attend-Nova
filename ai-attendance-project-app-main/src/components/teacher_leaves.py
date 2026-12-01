"""
Teacher-side leave UI:
  - teacher_tab_leave_requests():   the "Leave Requests" tab
  - leave_view_dialog(req):         read the application and proof
  - leave_decision_dialog(req, t):  approve / reject with stamp
  - teacher_signature_settings(id): upload the digital signature
"""

from datetime import date

import streamlit as st

from src.database.leave_db import (
    decide_leave_request,
    get_leaves_for_teacher,
    get_teacher_signature_path,
    release_pending_attendance_for_leave,
    set_teacher_signature_path,
    sync_attendance_status_for_leave,
)
from src.utils.leave_notifier import send_leave_decision_email
from src.utils.leave_storage import (
    download_bytes,
    file_extension,
    get_signed_url,
    upload_bytes,
)
from src.utils.leave_summary import ai_review_label, leave_period_text, summarize_leave_request
from src.utils.pdf_utils import apply_decision_stamp
from src.utils.signature_utils import prepare_signature_png
from src.utils.time_utils import now_ist

STATUS_BADGES = {
    "pending_verification": "🟡 Pending",
    "approved": "🟢 Approved",
    "rejected": "🔴 Rejected",
}
IMAGE_TYPES = ("jpg", "jpeg", "png")


def _requested_range(req):
    start = date.fromisoformat(str(req.get("requested_start_date") or req["start_date"])[:10])
    end = date.fromisoformat(str(req.get("requested_end_date") or req["end_date"])[:10])
    return start, end


# ------------------------------------------------------------------
# The tab
# ------------------------------------------------------------------

def teacher_tab_leave_requests():
    teacher_data = st.session_state.teacher_data
    teacher_id = teacher_data["teacher_id"]

    st.header("Leave Requests")
    view = st.radio(
        "Show",
        ["Pending", "Decided"],
        horizontal=True,
        key="leave_requests_view",
        label_visibility="collapsed",
    )

    with st.spinner("Loading leave requests..."):
        try:
            requests_list = get_leaves_for_teacher(teacher_id, pending_only=(view == "Pending"))
        except Exception as e:
            st.error(f"Could not load leave requests: {e}")
            return

    if not requests_list:
        st.info("No pending leave requests." if view == "Pending" else "No decided requests yet.")
        return

    for req in requests_list:
        _render_request_card(req, teacher_data)


def _render_request_card(req, teacher_data):
    student = req.get("students") or {}
    subject = req.get("subjects") or {}
    summary = summarize_leave_request(req)
    badge = STATUS_BADGES.get(req.get("status"), str(req.get("status")))

    with st.container(border=True):
        info_col, action_col = st.columns([4, 1.4], vertical_alignment="top")

        with info_col:
            st.markdown(
                f"**{student.get('name', 'Student')}**  ·  "
                f"{subject.get('name', 'Subject')} ({subject.get('subject_code', '')})"
            )
            st.caption(f"{badge}  ·  {leave_period_text(req)}")
            st.write(summary["text"])
            ai_label = ai_review_label(req)
            if ai_label:
                st.caption(f"🤖 AI review: {ai_label} (the final decision is yours)")
            for flag in summary["flags"]:
                st.caption(f"⚠️ {flag}")

        with action_col:
            if st.button(
                "View",
                key=f"leave_view_btn_{req['id']}",
                use_container_width=True,
                icon=":material/visibility:",
            ):
                leave_view_dialog(req)

            if req.get("status") == "pending_verification":
                if st.button(
                    "Review",
                    type="primary",
                    key=f"leave_review_btn_{req['id']}",
                    use_container_width=True,
                    icon=":material/rate_review:",
                ):
                    leave_decision_dialog(req, teacher_data)


# ------------------------------------------------------------------
# View dialog
# ------------------------------------------------------------------

@st.dialog("Leave Application", width="large")
def leave_view_dialog(req):
    student = req.get("students") or {}
    subject = req.get("subjects") or {}

    st.markdown(f"### {student.get('name', 'Student')}")
    st.write(f"**Subject:** {subject.get('name', '-')} ({subject.get('subject_code', '')})")
    st.write(f"**Requested period:** {leave_period_text(req)}")
    st.write(f"**Status:** {STATUS_BADGES.get(req.get('status'), req.get('status'))}")

    st.markdown("**Reason (student's own words):**")
    st.write(req.get("reason") or "-")

    if req.get("review_note"):
        st.write(f"**Your note:** {req['review_note']}")

    link_col1, link_col2 = st.columns(2)

    application_path = req.get("stamped_pdf_path") or req.get("application_pdf_path")
    if application_path:
        url = get_signed_url(application_path)
        if url:
            with link_col1:
                label = "Open stamped PDF" if req.get("stamped_pdf_path") else "Open application PDF"
                st.link_button(label, url, use_container_width=True)

    proof_path = req.get("document_path")
    if proof_path:
        proof_url = get_signed_url(proof_path)
        if proof_url:
            with link_col2:
                st.link_button("Open proof", proof_url, use_container_width=True)

        if file_extension(proof_path) in IMAGE_TYPES:
            try:
                st.image(download_bytes(proof_path), caption="Proof", use_container_width=True)
            except Exception:
                st.caption("The proof image could not be previewed. Use the Open proof button.")
    else:
        st.caption("No proof was attached.")


# ------------------------------------------------------------------
# Decision dialog
# ------------------------------------------------------------------

@st.dialog("Review Leave Request", width="large")
def leave_decision_dialog(req, teacher_data):
    teacher_id = teacher_data["teacher_id"]
    student = req.get("students") or {}
    subject = req.get("subjects") or {}
    leave_id = req["id"]

    req_start, req_end = _requested_range(req)

    st.markdown(f"### {student.get('name', 'Student')}")
    st.write(f"**Subject:** {subject.get('name', '-')}  ·  **Requested:** {leave_period_text(req)}")
    st.write(f"**Reason:** {req.get('reason') or '-'}")

    decision = st.radio(
        "Decision",
        ["Approve", "Reject"],
        horizontal=True,
        key=f"leave_decision_choice_{leave_id}",
    )
    granted = decision == "Approve"

    approved_start, approved_end = req_start, req_end
    if granted:
        st.info(
            "For the dates below, the student's attendance is marked 'On leave' "
            "automatically when you take attendance, even if you do not tick them."
        )
        date_col1, date_col2 = st.columns(2)
        with date_col1:
            approved_start = st.date_input(
                "Attendance free from",
                value=req_start,
                min_value=req_start,
                max_value=req_end,
                key=f"leave_free_from_{leave_id}",
            )
        with date_col2:
            approved_end = st.date_input(
                "Attendance free until",
                value=req_end,
                min_value=req_start,
                max_value=req_end,
                key=f"leave_free_until_{leave_id}",
            )

    note = st.text_input(
        "Note for the student (optional)",
        max_chars=200,
        key=f"leave_decision_note_{leave_id}",
    )

    signature_path = get_teacher_signature_path(teacher_id)
    if not signature_path:
        st.warning(
            "You have not saved a digital signature yet, so the stamp will say 'Signed'. "
            "Add one in Profile Settings, under Digital Signature."
        )

    if not st.button(
        f"Confirm: {decision}",
        type="primary",
        use_container_width=True,
        key=f"leave_decision_confirm_{leave_id}",
    ):
        return

    if granted and approved_end < approved_start:
        st.error("'Free until' cannot be before 'Free from'.")
        return
    if not req.get("application_pdf_path"):
        st.error("This request has no application PDF to stamp.")
        return

    sync_failed = False
    email_ok = False
    try:
        with st.spinner("Stamping and saving your decision..."):
            original_pdf = download_bytes(req["application_pdf_path"])
            signature_png = download_bytes(signature_path) if signature_path else None

            stamped_pdf = apply_decision_stamp(
                original_pdf,
                granted,
                teacher_data["name"],
                now_ist().strftime("%d %b %Y"),
                signature_png,
            )
            stamped_path = req["application_pdf_path"].rsplit("/", 1)[0] + "/stamped.pdf"
            upload_bytes(stamped_path, stamped_pdf, "application/pdf")

            decided = decide_leave_request(
                leave_id,
                teacher_id,
                granted,
                approved_start,
                approved_end,
                note.strip(),
                stamped_path,
            )
            if decided is None:
                st.warning("This request was already decided.")
                return

            release_pending_attendance_for_leave(leave_id)
            if granted:
                try:
                    sync_attendance_status_for_leave(decided)
                except Exception:
                    sync_failed = True

            email_ok, _ = send_leave_decision_email(
                student.get("email"),
                student.get("name", "Student"),
                subject.get("name", ""),
                teacher_data["name"],
                granted,
                approved_start,
                approved_end,
                note.strip(),
                stamped_pdf,
            )
    except Exception as e:
        st.error(f"Could not save your decision: {e}")
        return

    st.cache_data.clear()
    if sync_failed:
        st.toast("Saved, but already-saved attendance could not be updated automatically.")
    elif email_ok:
        st.toast(f"Leave {'approved' if granted else 'rejected'}. The student has been emailed.")
    else:
        st.toast(f"Leave {'approved' if granted else 'rejected'}. (No email sent: student email missing or failed.)")
    st.rerun()


# ------------------------------------------------------------------
# Signature settings (rendered inside the teacher profile popover)
# ------------------------------------------------------------------

def teacher_signature_settings(teacher_id):
    with st.expander("✍️ Digital Signature"):
        saved_path = get_teacher_signature_path(teacher_id)
        if saved_path:
            try:
                st.image(download_bytes(saved_path), width=200, caption="Your saved signature")
            except Exception:
                st.caption("Your saved signature could not be loaded.")
        else:
            st.caption("No signature saved yet.")

        st.caption(
            "Sign with dark ink on plain white paper, take a clear photo or scan, "
            "and upload it here. It appears inside the approval stamp."
        )
        uploaded = st.file_uploader(
            "Upload signature image",
            type=["png", "jpg", "jpeg"],
            key="teacher_signature_upload",
        )

        if st.button("Save signature", key="save_teacher_signature_btn", use_container_width=True):
            if uploaded is None:
                st.warning("Please choose an image first.")
                return
            try:
                signature_png = prepare_signature_png(uploaded.getvalue())
                storage_path = f"signatures/{teacher_id}/signature.png"
                upload_bytes(storage_path, signature_png, "image/png")
                set_teacher_signature_path(teacher_id, storage_path)
                st.toast("Signature saved!")
                st.rerun()
            except ValueError as e:
                st.error(str(e))
            except Exception as e:
                st.error(f"Could not save the signature: {e}")
