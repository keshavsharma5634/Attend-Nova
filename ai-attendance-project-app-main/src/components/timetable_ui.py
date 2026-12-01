"""Admin editor for the weekly class times of one subject."""
from datetime import time

import pandas as pd
import streamlit as st

from src.components.table_ui import render_table
from src.database import schedule_db as sdb
from src.utils import timetable as tt


def timetable_editor(actor, subject):
    sid = subject["subject_id"]
    slots = sdb.list_slots((sid,))
    st.caption(
        "Weekly class times of this subject. Teachers see which class is running now, and in Settings you can "
        "limit attendance to these times."
    )
    render_table(
        pd.DataFrame([
            {"Day": tt.WEEKDAYS[s["weekday"]], "From": tt.clock(s["start_time"]), "To": tt.clock(s["end_time"]), "Room": s.get("room") or ""}
            for s in slots
        ]),
        empty_text="No class times added yet.",
    )

    with st.form(f"slotform_{sid}", border=True):
        c1, c2, c3, c4 = st.columns([1.4, 1, 1, 1.3])
        day = c1.selectbox("Day", tt.WEEKDAYS, key=f"slot_day_{sid}")
        start = c2.time_input("From", value=time(10, 0), step=300, key=f"slot_from_{sid}")
        end = c3.time_input("To", value=time(11, 0), step=300, key=f"slot_to_{sid}")
        room = c4.text_input("Room (optional)", key=f"slot_room_{sid}")
        add = st.form_submit_button("Add class time", type="primary")
    if add:
        try:
            sdb.add_slot(actor, sid, tt.WEEKDAYS.index(day), start.strftime("%H:%M"), end.strftime("%H:%M"), room)
            st.toast("Class time added.")
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))

    if slots:
        labels = {f"{tt.slot_label(s)}{' - ' + s['room'] if s.get('room') else ''}": s["slot_id"] for s in slots}
        c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
        pick = c1.selectbox("Remove a class time", list(labels), key=f"slot_pick_{sid}")
        if c2.button("Remove", width="stretch", key=f"slot_del_{sid}"):
            sdb.delete_slot(actor, labels[pick], sid)
            st.toast("Removed.")
            st.rerun()
