"""Dashboard card that lists upcoming holidays and exams for the batches of the given subjects."""
import html

import streamlit as st

from src.database import schedule_db as sdb


def _dates(holiday):
    start, end = str(holiday["from_date"]), str(holiday["to_date"])
    return start if start == end else f"{start} to {end}"


def holiday_notice(subjects, limit_days=30):
    """subjects: subject rows (with batch fields), or None for every holiday. Shows nothing when no holiday or exam is coming up."""
    try:
        if subjects is None:   # the admin sees every holiday
            from datetime import timedelta
            from src.utils.time_utils import now_ist
            last = (now_ist().date() + timedelta(days=limit_days)).isoformat()
            rows = [h for h in sdb.list_holidays() if str(h["from_date"]) <= last]
        else:
            rows = sdb.holidays_for_subjects(list(subjects), limit_days)
    except Exception:
        return
    if not rows:
        return
    body = "".join(
        f'<div class="an-today-row"><span class="an-today-time">{html.escape(_dates(h))}</span>'
        f'<span><b>{html.escape(h["title"])}</b> &middot; {"Exam" if h.get("kind") == "exam" else "Holiday"}'
        f'{"<br><small>" + html.escape(h["batch_label"]) + "</small>" if h.get("batch_label") else ""}</span></div>'
        for h in rows[:8]
    )
    st.markdown(f'<div class="an-today an-sub"><div class="an-today-title">Holidays and exams</div>{body}</div>', unsafe_allow_html=True)
