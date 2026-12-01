"""Hand a class over to another teacher for one day. Used by the admin and by the subject's own teacher."""
import pandas as pd
import streamlit as st

from src.components.table_ui import render_table
from src.database import schedule_db as sdb
from src.database.admin_db import list_teachers
from src.utils.time_utils import now_ist


def substitute_panel(actor, subject, original_teacher_id, key):
    sid = subject["subject_id"]
    upcoming = sdb.list_substitutions(subject_id=sid)
    render_table(
        pd.DataFrame([{"Date": r["on_date"], "Time": r.get("class_time") or "No time set", "Substitute": r["substitute_name"], "Reason": r.get("reason") or ""} for r in upcoming]),
        empty_text="No substitute is planned for this subject.",
    )

    if upcoming:
        labels = {f"{r['on_date']} - {r['substitute_name']}": r["sub_id"] for r in upcoming}
        c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
        pick = c1.selectbox("Cancel a substitute", list(labels), key=f"{key}_cancel_pick")
        if c2.button("Cancel", width="stretch", key=f"{key}_cancel"):
            sdb.cancel_substitution(actor, labels[pick], sid)
            st.toast("Substitute cancelled.")
            st.rerun()

    others = [t for t in list_teachers() if t["teacher_id"] != original_teacher_id]
    if not others:
        st.info("There is no other teacher to hand the class to.")
        return
    labels = {f"{t['name']} ({t['username']})": t["teacher_id"] for t in others}
    with st.form(f"{key}_form", border=True):
        c1, c2 = st.columns(2)
        day = c1.date_input("Date", value=now_ist().date(), min_value=now_ist().date(), key=f"{key}_date")
        teacher = c2.selectbox("Substitute teacher", list(labels), key=f"{key}_teacher")
        reason = st.text_input("Reason (optional)", key=f"{key}_reason", max_chars=120)
        go = st.form_submit_button("Assign substitute", type="primary")
    if go:
        try:
            note = sdb.create_substitution(actor, sid, original_teacher_id, labels[teacher], day.isoformat(), reason)
            st.toast("Substitute assigned.")
            if note:
                st.toast(note)
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
