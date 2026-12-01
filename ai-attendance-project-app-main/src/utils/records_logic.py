"""
Pure logic for the teacher's Attendance Records page: groups attendance logs into
class sessions and summarises them per day, per student and per period.
"""

import re
from datetime import datetime, timedelta

from src.utils.attendance_calendar import ABSENT, ON_LEAVE, PENDING, PRESENT, log_status
from src.utils.time_utils import IST

WEEK_STARTS_ON = 0  # 0 = Monday, 6 = Sunday
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def parse_log_datetime(timestamp):
    """Stored timestamp string -> timezone aware datetime in IST."""
    text = str(timestamp).replace("Z", "+00:00").replace(" ", "T")
    text = re.sub(r"\.(\d+)", lambda m: "." + m.group(1)[:6].ljust(6, "0"), text)
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=IST)
    return parsed.astimezone(IST)


def build_sessions(logs, subject_names):
    """
    One session = all logs of one subject saved at the same second.
    Returns a list of dicts sorted by time, newest first:
    {subject_id, subject, start, date, present, absent, on_leave, pending} (the last four are sorted id lists).
    """
    grouped = {}
    for log in logs:
        key = (log["subject_id"], str(log["timestamp"])[:19])
        session = grouped.get(key)
        if session is None:
            start = parse_log_datetime(log["timestamp"])
            session = {
                "subject_id": log["subject_id"],
                "subject": subject_names.get(log["subject_id"], "Subject"),
                "start": start,
                "date": start.date(),
                PRESENT: set(), ABSENT: set(), ON_LEAVE: set(), PENDING: set(),
            }
            grouped[key] = session
        session[log_status(log)].add(log["student_id"])

    sessions = []
    for session in grouped.values():
        for status in (PRESENT, ABSENT, ON_LEAVE, PENDING):
            session[status] = sorted(session[status])
        sessions.append(session)
    return sorted(sessions, key=lambda s: s["start"], reverse=True)


def period_range(kind, anchor):
    """(start_date, end_date) of the day, week or month that contains the anchor date."""
    if kind == "Day":
        return anchor, anchor
    if kind == "Week":
        start = anchor - timedelta(days=(anchor.weekday() - WEEK_STARTS_ON) % 7)
        return start, start + timedelta(days=6)
    first = anchor.replace(day=1)
    next_month = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    return first, next_month - timedelta(days=1)


def sessions_in(sessions, start, end, subject_id=None):
    return [
        s for s in sessions
        if start <= s["date"] <= end and (subject_id is None or s["subject_id"] == subject_id)
    ]


def percent(present, absent):
    """Attendance percentage ignoring leave; None when nothing was counted."""
    total = present + absent
    return round(100 * present / total) if total else None


def period_totals(sessions):
    present = sum(len(s[PRESENT]) for s in sessions)
    absent = sum(len(s[ABSENT]) + len(s[PENDING]) for s in sessions)
    leave = sum(len(s[ON_LEAVE]) for s in sessions)
    return {"classes": len(sessions), "present": present, "absent": absent, "on_leave": leave, "percent": percent(present, absent)}


def day_summaries(sessions, start, end, include_empty):
    """One row per calendar day of the period."""
    by_day = {}
    for s in sessions:
        by_day.setdefault(s["date"], []).append(s)

    rows, day = [], start
    while day <= end:
        day_sessions = by_day.get(day, [])
        if day_sessions or include_empty:
            totals = period_totals(day_sessions)
            rows.append({"date": day, "weekday": DAY_NAMES[day.weekday()], "sessions": day_sessions, **totals})
        day += timedelta(days=1)
    return rows


def student_summaries(sessions, names):
    """Per student over the period, lowest attendance first."""
    counts = {}
    for s in sessions:
        for status, key in ((PRESENT, "present"), (ABSENT, "absent"), (PENDING, "absent"), (ON_LEAVE, "on_leave")):
            for student_id in s[status]:
                row = counts.setdefault(student_id, {"present": 0, "absent": 0, "on_leave": 0})
                row[key] += 1
    rows = []
    for student_id, row in counts.items():
        rows.append({
            "student_id": student_id,
            "name": names.get(student_id, f"Student {student_id}"),
            **row,
            "percent": percent(row["present"], row["absent"]),
        })
    return sorted(rows, key=lambda r: (r["percent"] is None, r["percent"] if r["percent"] is not None else 0, r["name"].lower()))


def flat_rows(sessions, names):
    """Rows for the CSV download: one per student per session."""
    rows = []
    for s in sorted(sessions, key=lambda x: x["start"]):
        for status, label in ((PRESENT, "Present"), (ABSENT, "Absent"), (PENDING, "Absent (leave pending)"), (ON_LEAVE, "On leave")):
            for student_id in s[status]:
                rows.append({
                    "Date": s["date"].isoformat(),
                    "Time": s["start"].strftime("%I:%M %p"),
                    "Subject": s["subject"],
                    "Student": names.get(student_id, f"Student {student_id}"),
                    "Status": label,
                })
    return rows
