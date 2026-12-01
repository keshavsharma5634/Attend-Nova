"""Student dashboard sections: today's classes, attendance planner, streaks and badges."""
import html

import pandas as pd
import streamlit as st

from src.components.table_ui import render_table
from src.database import schedule_db as sdb
from src.utils import timetable as tt
from src.utils.insights import compute_badges, planner_rows
from src.utils.time_utils import now_ist


def today_classes_section(subject_by_id):
    """subject_by_id: {subject_id: subject row} of the student's subjects."""
    if not subject_by_id:
        return
    now = now_ist()
    slots = tt.slots_on(sdb.list_slots(tuple(subject_by_id)), now.weekday())
    off = {sid: sdb.holiday_for(sub) for sid, sub in subject_by_id.items()}
    off_titles = sorted({f"{h['title']}" for h in off.values() if h and h.get("kind") == "holiday"})
    slots = [s for s in slots if not (off.get(s["subject_id"]) and off[s["subject_id"]].get("kind") == "holiday")]
    substitutes = {r["subject_id"]: r for r in sdb.list_substitutions() if r["on_date"] == now.date().isoformat() and r["subject_id"] in subject_by_id}
    if not slots and not substitutes:
        if off_titles:
            st.markdown(f'<div class="an-today"><div class="an-today-title">No classes today</div><div class="an-today-row"><span><b>{html.escape(", ".join(off_titles))}</b> &middot; Holiday</span></div></div>', unsafe_allow_html=True)
        return
    items = []
    for slot in slots:
        subject = subject_by_id[slot["subject_id"]]
        extra = f" &middot; Room {html.escape(slot['room'])}" if slot.get("room") else ""
        sub = substitutes.get(slot["subject_id"])
        extra += f" &middot; Substitute: {html.escape(sub['substitute_name'])}" if sub else ""
        items.append(
            f'<div class="an-today-row"><span class="an-today-time">{tt.clock(slot["start_time"])} - {tt.clock(slot["end_time"])}</span>'
            f'<span><b>{html.escape(subject["name"])}</b>{extra}</span></div>'
        )
    st.markdown(f'<div class="an-today"><div class="an-today-title">Today\'s classes</div>{"".join(items)}</div>', unsafe_allow_html=True)


def planner_section(subject_names, logs_by_subject, target):
    st.caption(f"How many classes you can miss, or must attend in a row, to stay at {target}% in each subject.")
    rows = planner_rows(subject_names, logs_by_subject, target)
    render_table(pd.DataFrame(rows), percent_column="Attendance %", percent_limit=target, empty_text="You are not enrolled in any subject yet.")


def badges_section(logs, target):
    result = compute_badges(logs, target)
    streaks = (
        f'<div class="an-streaks">'
        f'<div class="an-streak"><b>{result["current_streak"]}</b><span>Current streak</span></div>'
        f'<div class="an-streak"><b>{result["best_streak"]}</b><span>Best streak</span></div>'
        f'<div class="an-streak"><b>{result["sessions"]}</b><span>Classes counted</span></div>'
        f"</div>"
    )
    cards = "".join(
        f'<div class="an-badge {"earned" if b["earned"] else "locked"}"><span class="an-badge-ico">{b["icon"]}</span>'
        f'<b>{html.escape(b["title"])}</b><small>{html.escape(b["desc"])}</small>'
        f'<em>{"Earned" if b["earned"] else html.escape(b["progress"])}</em></div>'
        for b in result["badges"]
    )
    st.markdown(streaks + f'<div class="an-badges">{cards}</div>', unsafe_allow_html=True)
    st.caption("A streak counts classes you attended one after another. Approved leave does not break it.")
