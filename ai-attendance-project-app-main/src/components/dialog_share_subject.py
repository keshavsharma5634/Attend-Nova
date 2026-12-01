import io

import segno
import streamlit as st

from src.database.admin_db import ensure_subject_nonce, rotate_subject_nonce
from src.utils.batch import row_label
from src.utils.security import make_enroll_token

QR_VALID_HOURS = 24


@st.dialog("Enrollment QR code")
def share_subject_dialog(subject):
    """
    Shows the signed QR code for a subject. There is no link and no plain subject code:
    students must scan this inside the app while logged in.
    """
    subject_id = subject["subject_id"]
    teacher_id = subject["teacher_id"]

    st.markdown(f"**{subject['name']}**")
    batch = row_label(subject)
    if batch:
        st.caption(f"Batch: {batch}")
    else:
        st.warning("This subject has no batch yet. Ask the admin to set it, otherwise no student can enroll.")

    nonce = ensure_subject_nonce(subject_id, teacher_id)
    if not nonce:
        st.error("Could not prepare the QR code for this subject.")
        return

    token = make_enroll_token(subject_id, teacher_id, nonce, ttl_hours=QR_VALID_HOURS)
    out = io.BytesIO()
    segno.make(token, error="m").save(out, kind="png", scale=8, border=2)
    st.image(out.getvalue(), width=300)

    st.info(
        f"Students open their dashboard, choose 'Scan QR' and scan this code. "
        f"It works for {QR_VALID_HOURS} hours and only for students of this batch."
    )
    if st.button("Make a new QR (old one stops working)", icon=":material/refresh:", width="stretch"):
        if rotate_subject_nonce(subject_id, teacher_id):
            st.toast("New QR created. The old QR no longer works.")
            st.rerun(scope="fragment")
