"""
Pure logic and HTML for the attendance calendars. No database or Streamlit
calls here, so it is easy to test.

Rules:
  - A "session day" is a calendar date (IST) with at least one attendance log
    for the subject.
  - Percentage = attended / (session days - approved leave days).
    Approved leave is excused. Pending leave counts as absent until approved.
  - Class days are assumed to be Monday to Friday.
"""

import calendar
import re
from collections import defaultdict
from datetime import date, datetime, timedelta

from src.utils.time_utils import IST, now_ist

LOW_ATTENDANCE_PERCENT = 75
CLASS_WEEKDAYS = (0, 1, 2, 3, 4)  # Monday to Friday

PRESENT, ABSENT, ON_LEAVE, PENDING = "present", "absent", "on_leave", "pending_verification"


def parse_log_date(timestamp):
    """Date (IST) of a stored timestamp string."""
    text = str(timestamp).replace("Z", "+00:00").replace(" ", "T")
    # Older Python versions need exactly 6 fraction digits.
    text = re.sub(r"\.(\d+)", lambda m: "." + m.group(1)[:6].ljust(6, "0"), text)
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        return parsed.date()
    return parsed.astimezone(IST).date()


def log_status(log):
    status = log.get("status")
    if status in (PRESENT, ABSENT, ON_LEAVE, PENDING):
        return status
    return PRESENT if log.get("is_present") else ABSENT


def percentage(attended, sessions, leave_days=0):
    """Returns an int percentage, or None when there is nothing to measure yet."""
    counted = sessions - leave_days
    if counted <= 0:
        return None
    return round(100 * attended / counted)


def student_day_map(logs):
    """{date: status} for one student in one subject. Present beats other statuses."""
    days = {}
    for log in logs:
        day, status = parse_log_date(log["timestamp"]), log_status(log)
        if days.get(day) != PRESENT:
            days[day] = status
    return days


def student_percentage(logs):
    days = student_day_map(logs)
    attended = sum(1 for s in days.values() if s == PRESENT)
    leave = sum(1 for s in days.values() if s == ON_LEAVE)
    return percentage(attended, len(days), leave), len(days), attended


def teacher_day_map(logs):
    """{date: {'present': n, 'absent': n, 'on_leave': n, 'total': n}} for one subject."""
    days = defaultdict(lambda: {"present": 0, "absent": 0, "on_leave": 0, "total": 0})
    seen = set()
    for log in logs:
        day = parse_log_date(log["timestamp"])
        key = (day, log.get("student_id"))
        if key in seen:
            continue
        seen.add(key)
        status = log_status(log)
        bucket = "present" if status == PRESENT else "on_leave" if status == ON_LEAVE else "absent"
        days[day][bucket] += 1
        days[day]["total"] += 1
    return dict(days)


def subject_average_percentage(logs):
    """Average attendance of all students in a subject (excused leave left out)."""
    day_map = teacher_day_map(logs)
    present = sum(d["present"] for d in day_map.values())
    counted = sum(d["present"] + d["absent"] for d in day_map.values())
    return percentage(present, counted), len(day_map)


def percent_color(value):
    if value is None:
        return "#94a3b8"
    if value >= LOW_ATTENDANCE_PERCENT:
        return "#16a34a"
    if value >= 60:
        return "#d97706"
    return "#dc2626"


# ─── Calendar HTML ───

CSS = """
<style>
.ac-wrap{font-family:inherit;max-width:520px;margin:0 auto}
.ac-grid{display:grid;grid-template-columns:repeat(7,1fr);gap:6px}
.ac-head{text-align:center;font-size:.75rem;font-weight:600;color:#64748b;padding:4px 0}
.ac-cell{aspect-ratio:1/1;border-radius:12px;display:flex;flex-direction:column;align-items:center;
  justify-content:center;font-size:.9rem;font-weight:500;border:1px solid #e2e8f0;background:#fff;color:#1e293b}
.ac-empty{border:none;background:transparent}
.ac-sub{font-size:.62rem;font-weight:400;opacity:.85}
.ac-present{background:#dcfce7;border-color:#86efac;color:#166534}
.ac-absent{background:#fee2e2;border-color:#fca5a5;color:#991b1b}
.ac-leave{background:#dbeafe;border-color:#93c5fd;color:#1e40af}
.ac-pending{background:#fef3c7;border-color:#fcd34d;color:#92400e}
.ac-taken{background:#dcfce7;border-color:#86efac;color:#166534}
.ac-missed{background:#fff7ed;border-color:#fdba74;color:#9a3412}
.ac-off{background:#f8fafc;color:#94a3b8}
.ac-future{opacity:.35}
.ac-today{outline:3px solid #0f172a;outline-offset:1px;font-weight:800;box-shadow:0 2px 8px rgba(15,23,42,.35)}
.ac-today.ac-off{background:#0f172a;color:#fff;border-color:#0f172a}
.ac-legend{display:flex;flex-wrap:wrap;gap:12px;margin-top:14px;font-size:.78rem;color:#475569}
.ac-dot{display:inline-block;width:11px;height:11px;border-radius:4px;margin-right:5px;vertical-align:-1px;border:1px solid #cbd5e1}
</style>
"""

WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _legend(items):
    return '<div class="ac-legend">' + "".join(
        f'<span><span class="ac-dot {cls}"></span>{label}</span>' for cls, label in items
    ) + "</div>"


def _render(year, month, cell_for_day, legend_items):
    today = now_ist().date()
    parts = [CSS, '<div class="ac-wrap"><div class="ac-grid">']
    parts += [f'<div class="ac-head">{n}</div>' for n in WEEKDAY_NAMES]
    for week in calendar.Calendar(firstweekday=0).monthdatescalendar(year, month):
        for day in week:
            if day.month != month:
                parts.append('<div class="ac-cell ac-empty"></div>')
                continue
            css_class, sub = cell_for_day(day)
            classes = ["ac-cell", css_class]
            if day > today:
                classes.append("ac-future")
            if day == today:
                classes.append("ac-today")
            sub_html = f'<span class="ac-sub">{sub}</span>' if sub else ""
            parts.append(f'<div class="{" ".join(classes)}">{day.day}{sub_html}</div>')
    parts.append("</div>")
    parts.append(_legend(legend_items))
    parts.append("</div>")
    return "".join(parts)


def student_calendar_html(year, month, day_map):
    labels = {PRESENT: ("ac-present", "Present"), ABSENT: ("ac-absent", "Absent"),
              ON_LEAVE: ("ac-leave", "Leave"), PENDING: ("ac-pending", "Pending")}

    def cell(day):
        status = day_map.get(day)
        return labels[status] if status else ("ac-off", "")

    return _render(year, month, cell, [
        ("ac-present", "Present"), ("ac-absent", "Absent"), ("ac-leave", "On leave"),
        ("ac-pending", "Leave pending"), ("ac-off", "No class"),
    ])


def teacher_calendar_html(year, month, day_map, start_date):
    today = now_ist().date()

    def cell(day):
        info = day_map.get(day)
        if info:
            return "ac-taken", f"{info['present']}/{info['total']}"
        if day.weekday() not in CLASS_WEEKDAYS:
            return "ac-off", ""
        if start_date and start_date <= day < today:
            return "ac-missed", "none"
        return "ac-off", ""

    return _render(year, month, cell, [
        ("ac-taken", "Attendance taken (present/total)"),
        ("ac-missed", "Not taken"), ("ac-off", "Weekend"),
    ])


def month_shift(year, month, delta):
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def bunk_forecast(attended, sessions, leave_days=0, target=LOW_ATTENDANCE_PERCENT):
    """
    Returns a plain-English line about the target percentage.
      - above target: how many classes can be missed and still stay at target
      - below target: how many classes in a row must be attended to reach it
    Returns None when there are no classes yet.
    """
    counted = sessions - leave_days
    if counted <= 0:
        return None
    current = 100 * attended / counted
    if current >= target:
        safe = int((100 * attended) // target - counted)
        if safe <= 0:
            return f"You are at the {target}% limit. Missing the next class will take you below it."
        word = "class" if safe == 1 else "classes"
        return f"You can miss {safe} more {word} and still stay at {target}% or above."
    need = -(-(target * counted - 100 * attended) // (100 - target))
    word = "class" if need == 1 else "classes"
    return f"Attend the next {need} {word} in a row to reach {target}%."


def student_summary(logs):
    """(attended, sessions, leave_days, percent) for one student's logs in one subject."""
    days = student_day_map(logs)
    attended = sum(1 for s in days.values() if s == PRESENT)
    leave = sum(1 for s in days.values() if s == ON_LEAVE)
    return attended, len(days), leave, percentage(attended, len(days), leave)
