"""Add classroom photos by camera or upload. Tabs switch on the page, so the popup stays open."""
import streamlit as st
from PIL import Image


@st.dialog("Add classroom photos", width="large")
def add_photos_dialog():
    images = st.session_state.setdefault("attendance_images", [])
    round_id = st.session_state.get("photo_round", 0)
    st.caption(f"{len(images)} photo(s) added so far")

    camera_tab, upload_tab = st.tabs(["Camera", "Upload"])

    with camera_tab:
        shot = st.camera_input("Take a photo", key=f"photo_cam_{round_id}")
        if shot and st.button("Add this photo", type="primary", width="stretch", key=f"photo_cam_add_{round_id}"):
            images.append(Image.open(shot).convert("RGB"))
            st.session_state["photo_round"] = round_id + 1
            st.rerun(scope="fragment")

    with upload_tab:
        files = st.file_uploader(
            "Choose photos",
            type=["jpg", "jpeg", "png"],
            accept_multiple_files=True,
            key=f"photo_up_{round_id}",
        )
        if files and st.button(f"Add {len(files)} photo(s)", type="primary", width="stretch", key=f"photo_up_add_{round_id}"):
            for file in files:
                images.append(Image.open(file).convert("RGB"))
            st.session_state["photo_round"] = round_id + 1
            st.rerun(scope="fragment")

    if st.button("Done", width="stretch", key="photo_done"):
        st.rerun()
