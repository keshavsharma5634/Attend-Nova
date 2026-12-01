"""Dashboard notice that lists upcoming substitute classes for a student, a teacher or the admin."""
import html

import streamlit as st

from src.database import schedule_db as sdb


def _line(row, viewer, teacher_id):
    subject = html.escape(row["subject"])
    when = html.escape(str(row["on_date"]))
    original = html.escape(row["original_name"])
    substitute = html.escape(row["substitute_name"])
    by = html.escape(row["assigned_by"])
    info = [x for x in (row.get("class_time"), row.get("batch")) if x]
    batch = f"<br><small>{' &middot; '.join(html.escape(x) for x in info)}</small>" if info else ""
    why = f" &middot; Reason: {html.escape(row['reason'])}" if row.get("reason") else ""
    if viewer == "teacher" and row.get("substitute_teacher_id") == teacher_id:
        text = f"<b>{subject}</b>: you will take the class of {original}"
    elif viewer == "teacher":
        text = f"<b>{subject}</b>: your class goes to {substitute}"
    else:
        text = f"<b>{subject}</b>: {substitute} takes the class instead of {original}"
    return (
        f'<div class="an-today-row"><span class="an-today-time">{when}</span>'
        f"<span>{text}{batch}<br><small>{why.removeprefix(' &middot; ')}{' &middot; ' if why else ''}assigned by {by}</small></span></div>"
    )


def substitute_notice(viewer, subject_ids=None, teacher_id=None):
    """
    viewer: "student" (pass subject_ids), "teacher" (pass teacher_id) or "admin" (everything).
    Shows nothing when no substitute class is coming up.
    """
    try:
        if viewer == "teacher":
            rows = sdb.list_substitutions(teacher_id=teacher_id)
        else:
            rows = sdb.list_substitutions()
            if viewer == "student":
                allowed = set(subject_ids or [])
                rows = [r for r in rows if r["subject_id"] in allowed]
    except Exception:
        return
    if not rows:
        return
    title = {"student": "Substitute teacher notice", "teacher": "Substitute classes", "admin": "Upcoming substitute classes"}[viewer]
    body = "".join(_line(r, viewer, teacher_id) for r in rows[:8])
    more = f'<div class="an-today-row"><span>and {len(rows) - 8} more</span></div>' if len(rows) > 8 else ""
    st.markdown(f'<div class="an-today an-sub"><div class="an-today-title">{title}</div>{body}{more}</div>', unsafe_allow_html=True)
