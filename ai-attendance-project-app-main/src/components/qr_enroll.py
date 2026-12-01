"""Student side of QR enrollment: scan inside the app, then verify on the server."""

import cv2
import numpy as np
import streamlit as st
from PIL import Image

from src.database.admin_db import enroll_by_token
from src.utils.security import read_enroll_token


def decode_qr(image):
    """Reads one QR code from a PIL image. Returns the text, or '' when nothing could be read."""
    frame = cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2BGR)
    detector = cv2.QRCodeDetector()
    candidates = [frame]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    candidates.append(gray)
    candidates.append(cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
    candidates.append(cv2.resize(gray, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC))
    for candidate in candidates:
        text, _, _ = detector.detectAndDecode(candidate)
        if text:
            return text
    return ""


@st.dialog("Scan QR to enroll")
def qr_enroll_dialog(student_id):
    st.caption("Hold the QR code your teacher shows in front of the camera, then take the photo.")
    photo = st.camera_input("Scan QR", label_visibility="collapsed")
    if not photo:
        return

    text = decode_qr(Image.open(photo))
    if not text:
        st.error("No QR code found. Move closer, keep it steady and try again.")
        return

    payload, error = read_enroll_token(text)
    if error:
        st.error(error)
        return

    with st.spinner("Checking your batch and the subject..."):
        ok, message = enroll_by_token(student_id, payload)
    if ok:
        st.success(message)
        st.cache_data.clear()
        if st.button("Done", type="primary", width="stretch"):
            st.rerun()
    else:
        st.error(message)
