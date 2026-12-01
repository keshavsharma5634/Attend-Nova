"""Read-only weekly timetable shown to students and teachers."""
import html

import streamlit as st

from src.database import admin_db
from src.database import schedule_db as sdb
from src.utils import timetable as tt
from src.utils.time_utils import now_ist


def week_view(subject_by_id, audience):
    """
    subject_by_id: {subject_id: subject row (needs name, teacher_name, batch fields)}.
    audience: "student" shows the teacher, "teacher" shows the batch.
    """
    if not subject_by_id:
        st.info("You have no subjects yet, so there is no timetable.")
        return
    from src.utils.batch import row_label

    now = now_ist()
    today = now.date().isoformat()
    slots = sdb.list_slots(tuple(subject_by_id))
    if not slots:
        st.info("No timetable has been published for your classes yet.")
        return

    substitutes = {
        (r["subject_id"], r["on_date"]): r for r in sdb.list_substitutions() if r["subject_id"] in subject_by_id
    }
    columns = []
    for day in range(7):
        day_slots = tt.slots_on(slots, day)
        if not day_slots:
            continue
        rows = []
        for slot in day_slots:
            subject = subject_by_id[slot["subject_id"]]
            who = (
                f"Teacher: {subject.get('teacher_name') or '-'}" if audience == "student" else row_label(subject) or "-"
            )
            bits = [html.escape(who)]
            if slot.get("room"):
                bits.append(f"Room {html.escape(slot['room'])}")
            if slot.get("valid_to"):
                bits.append(f"until {html.escape(str(slot['valid_to']))}")
            rows.append(
                f'<div class="an-wk-slot"><span class="an-wk-time">{tt.clock(slot["start_time"])} - {tt.clock(slot["end_time"])}</span>'
                f'<b>{html.escape(subject["name"])}</b><small>{" &middot; ".join(bits)}</small></div>'
            )
        cls = "an-wk-day today" if day == now.weekday() else "an-wk-day"
        title = tt.WEEKDAYS[day] + (" &middot; Today" if day == now.weekday() else "")
        columns.append(f'<div class="{cls}"><div class="an-wk-head">{title}</div>{"".join(rows)}</div>')
    st.markdown(f'<div class="an-wk">{"".join(columns)}</div>', unsafe_allow_html=True)

    ends = sorted({str(s["valid_to"]) for s in slots if s.get("valid_to")})
    if ends:
        st.caption(f"This timetable is valid until {ends[-1]}.")


def subjects_with_teachers(subject_ids):
    """Subject rows (with teacher_name and batch fields) for just these ids."""
    wanted = set(subject_ids)
    return {s["subject_id"]: s for s in admin_db.list_subjects() if s["subject_id"] in wanted}
