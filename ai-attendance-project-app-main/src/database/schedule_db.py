"""Database functions for the timetable, substitute teachers and the minimum attendance setting."""
import html

import streamlit as st

from src.database.admin_db import get_setting, list_subjects, list_teachers, log_action
from src.database.config import supabase
from src.utils import mailer, timetable
from src.utils.batch import row_label, same_batch
from src.utils.time_utils import now_ist


# ---------------------------------------------------------------- settings
@st.cache_data(ttl=60, show_spinner=False)
def min_attendance():
    try:
        value = int(get_setting("min_attendance", "75"))
    except Exception:
        return 75
    return value if 1 <= value <= 100 else 75


@st.cache_data(ttl=60, show_spinner=False)
def timetable_mode():
    """'off' (ignore the timetable), 'warn' (show a warning) or 'block' (do not allow attendance outside class time)."""
    try:
        mode = get_setting("timetable_mode", "off")
    except Exception:
        return "off"
    return mode if mode in ("off", "warn", "block") else "off"


# ---------------------------------------------------------------- timetable
@st.cache_data(ttl=60, show_spinner=False)
def list_slots(subject_ids=None, all_dates=False):
    """
    Slots of the given subjects (a tuple of ids), or of every subject when None.
    Only slots visible today are returned, unless all_dates is True (the admin editor).
    """
    query = supabase.table("timetable_slots").select("*").order("weekday").order("start_time")
    if subject_ids is not None:
        if not subject_ids:
            return []
        query = query.in_("subject_id", list(subject_ids))
    rows = query.execute().data or []
    if not all_dates:
        today = now_ist().date().isoformat()
        rows = [r for r in rows if timetable.is_active(r, today)]
    return rows


def _conflict(subject_id, weekday, start, end, valid_from, valid_to):
    """Returns a message when the same teacher or the same batch already has a class at that time."""
    subjects = {s["subject_id"]: s for s in list_subjects()}
    subject = subjects.get(subject_id)
    if not subject:
        return ""
    related = {}
    for other in subjects.values():
        if other["subject_id"] == subject_id:
            continue
        if other.get("teacher_id") == subject.get("teacher_id"):
            related[other["subject_id"]] = "teacher"
        elif same_batch(other, subject):
            related[other["subject_id"]] = "batch"
    if not related:
        return ""
    for slot in list_slots(tuple(related), all_dates=True):
        if slot["weekday"] != weekday or not timetable.overlaps(weekday, start, end, [slot]):
            continue
        if not timetable.ranges_overlap(valid_from, valid_to, slot.get("valid_from"), slot.get("valid_to")):
            continue
        other = subjects[slot["subject_id"]]
        who = f"{subject.get('teacher_name') or 'This teacher'} already teaches" if related[slot["subject_id"]] == "teacher" else "This batch already has"
        return f"{who} {other['name']} on {timetable.WEEKDAYS[weekday]} {timetable.clock(slot['start_time'])} - {timetable.clock(slot['end_time'])}."
    return ""


def add_slot(actor, subject_id, weekday, start, end, room="", valid_from=None, valid_to=None):
    error = timetable.validate_slot(weekday, start, end)
    if error:
        raise ValueError(error)
    if valid_from and valid_to and str(valid_to) < str(valid_from):
        raise ValueError("The timetable must end after it starts.")
    for slot in list_slots((subject_id,), all_dates=True):
        if timetable.ranges_overlap(valid_from, valid_to, slot.get("valid_from"), slot.get("valid_to")) and timetable.overlaps(weekday, start, end, [slot]):
            raise ValueError("This overlaps another class of the same subject.")
    message = _conflict(subject_id, weekday, start, end, valid_from, valid_to)
    if message:
        raise ValueError(message)
    supabase.table("timetable_slots").insert({
        "subject_id": subject_id,
        "weekday": weekday,
        "start_time": timetable.clock(start),
        "end_time": timetable.clock(end),
        "room": (room or "").strip() or None,
        "valid_from": str(valid_from) if valid_from else None,
        "valid_to": str(valid_to) if valid_to else None,
    }).execute()
    log_action(actor, "slot_added", "subject", subject_id, f"{timetable.SHORT_DAYS[weekday]} {timetable.clock(start)}-{timetable.clock(end)}")


def set_slot_dates(actor, subject_ids, valid_from, valid_to):
    """Changes how long every class of these subjects stays visible."""
    if valid_to < valid_from:
        raise ValueError("The timetable must end after it starts.")
    if subject_ids:
        supabase.table("timetable_slots").update({"valid_from": str(valid_from), "valid_to": str(valid_to)}).in_("subject_id", list(subject_ids)).execute()
    log_action(actor, "timetable_dates_changed", "subject", None, f"{valid_from} to {valid_to}")


def delete_slot(actor, slot_id, subject_id=None):
    supabase.table("timetable_slots").delete().eq("slot_id", slot_id).execute()
    log_action(actor, "slot_deleted", "subject", subject_id, str(slot_id))


# ---------------------------------------------------------------- substitute teachers
@st.cache_data(ttl=60, show_spinner=False)
def list_substitutions(subject_id=None, teacher_id=None, upcoming_only=True):
    """
    Substitutions as dicts with subject and teacher names added.
    teacher_id matches the original OR the substitute teacher.
    """
    query = supabase.table("substitutions").select("*").order("on_date")
    if subject_id is not None:
        query = query.eq("subject_id", subject_id)
    if upcoming_only:
        query = query.gte("on_date", now_ist().date().isoformat())
    rows = query.execute().data or []
    if teacher_id is not None:
        rows = [r for r in rows if teacher_id in (r.get("original_teacher_id"), r.get("substitute_teacher_id"))]
    teacher_rows = list_teachers()
    teachers = {t["teacher_id"]: t["name"] for t in teacher_rows}
    by_username = {t["username"]: t["name"] for t in teacher_rows}
    subject_rows = {s["subject_id"]: s for s in list_subjects(include_archived=True)}
    subjects = {sid: s["name"] for sid, s in subject_rows.items()}
    all_slots = list_slots(tuple({r["subject_id"] for r in rows}), all_dates=True) if rows else []
    for row in rows:
        row["class_time"] = class_time_text(row["subject_id"], row["on_date"], all_slots)
        row["batch"] = row_label(subject_rows.get(row["subject_id"]) or {})
        creator = row.get("created_by") or ""
        row["by_admin"] = not creator.startswith("teacher:")
        row["assigned_by"] = "the admin" if row["by_admin"] else by_username.get(creator.split(":", 1)[1], "the teacher")
        row["subject"] = subjects.get(row["subject_id"], "Subject")
        row["original_name"] = teachers.get(row.get("original_teacher_id"), "-")
        row["substitute_name"] = teachers.get(row.get("substitute_teacher_id"), "-")
    return rows


def class_time_text(subject_id, on_date, slots=None):
    """'10:00 - 11:00 (Room R1)' for the subject's class on that date, '' when no time is set."""
    from datetime import date as _date
    day = str(on_date)
    weekday = _date.fromisoformat(day).weekday()
    if slots is None:
        slots = list_slots((subject_id,), all_dates=True)
    found = [s for s in slots if s["subject_id"] == subject_id and s["weekday"] == weekday and timetable.is_active(s, day)]
    parts = []
    for s in sorted(found, key=lambda s: str(s["start_time"])):
        text = f"{timetable.clock(s['start_time'])} - {timetable.clock(s['end_time'])}"
        parts.append(f"{text} (Room {s['room']})" if s.get("room") else text)
    return ", ".join(parts)


def create_substitution(actor, subject_id, original_teacher_id, substitute_teacher_id, on_date, reason=""):
    """Returns '' on success or a short note about the notification email."""
    if substitute_teacher_id == original_teacher_id:
        raise ValueError("Choose a different teacher.")
    if str(on_date) < now_ist().date().isoformat():
        raise ValueError("Pick today or a later date.")
    existing = supabase.table("substitutions").select("sub_id").eq("subject_id", subject_id).eq("on_date", str(on_date)).execute().data
    if existing:
        raise ValueError("This class already has a substitute on that date. Cancel it first.")

    supabase.table("substitutions").insert({
        "subject_id": subject_id,
        "original_teacher_id": original_teacher_id,
        "substitute_teacher_id": substitute_teacher_id,
        "on_date": str(on_date),
        "reason": (reason or "").strip() or None,
        "created_by": actor,
    }).execute()
    log_action(actor, "substitute_assigned", "subject", subject_id, f"{on_date} -> teacher {substitute_teacher_id}")

    return _notify_substitution(actor, subject_id, original_teacher_id, substitute_teacher_id, on_date, reason)


def _notify_substitution(actor, subject_id, original_teacher_id, substitute_teacher_id, on_date, reason):
    """
    Emails the people affected. A failed email must never undo the assignment.
    Always: the substitute and the students of the subject.
    When the admin made the change: the original teacher as well.
    The admin and the dashboards see every substitution without email.
    """
    try:
        teachers = {t["teacher_id"]: t for t in list_teachers()}
        subjects = {s["subject_id"]: s for s in list_subjects(include_archived=True)}
        name = (subjects.get(subject_id) or {}).get("name", "a class")
        original = teachers.get(original_teacher_id) or {}
        substitute = teachers.get(substitute_teacher_id) or {}
        by_admin = not str(actor).startswith("teacher:")
        who = "the admin" if by_admin else original.get("name", "the teacher")
        why = f" ({html.escape(reason.strip())})" if reason and reason.strip() else ""
        when = html.escape(str(on_date))
        at = class_time_text(subject_id, on_date)
        when_at = f"{when}, {html.escape(at)}" if at else when
        where = f" ({html.escape(row_label(subjects.get(subject_id) or {}))})" if row_label(subjects.get(subject_id) or {}) else ""
        subject_name = html.escape(name)

        mails = []
        if substitute.get("email"):
            mails.append((substitute["email"], f"Substitute class: {name} on {on_date}" + (f" at {at}" if at else ""),
                          f"<p>Dear {html.escape(substitute.get('name', 'Teacher'))},</p>"
                          f"<p>You are the substitute teacher for <b>{subject_name}</b>{where} on <b>{when_at}</b>{why}, assigned by {html.escape(who)}.</p>"
                          "<p>The class will appear in your Take Attendance list on that day.</p>"))
        if by_admin and original.get("email"):
            mails.append((original["email"], f"Your class {name} on {on_date} is handled by a substitute",
                          f"<p>Dear {html.escape(original.get('name', 'Teacher'))},</p>"
                          f"<p>The admin has assigned <b>{html.escape(substitute.get('name', 'another teacher'))}</b> to take <b>{subject_name}</b>{where} on <b>{when_at}</b>{why}.</p>"))
        links = supabase.table("subject_students").select("student_id").eq("subject_id", subject_id).execute().data or []
        ids = [r["student_id"] for r in links]
        students = supabase.table("students").select("name, email").in_("student_id", ids).execute().data if ids else []
        for student in students or []:
            if student.get("email"):
                mails.append((student["email"], f"Substitute teacher for {name} on {on_date}",
                              f"<p>Dear {html.escape(student.get('name', 'Student'))},</p>"
                              f"<p>Your <b>{subject_name}</b> class on <b>{when_at}</b> will be taken by "
                              f"<b>{html.escape(substitute.get('name', 'another teacher'))}</b> instead of {html.escape(original.get('name', 'your teacher'))}{why}.</p>"
                              f"<p>Assigned by {html.escape(who)}.</p>"))
        if not mails:
            return "No email addresses were found, so no email was sent."

        from src.utils.parallel import result_or, run_parallel
        futures = run_parallel(*[(lambda m=m: mailer.send_html(m[0], m[1], m[2])) for m in mails], workers=5)
        failed = [r for r in (result_or(f, (False, "error")) for f in futures) if not r[0]]
        return f"{len(failed)} of {len(mails)} notification email(s) failed: {failed[0][1]}" if failed else ""
    except Exception as exc:
        return f"The substitute was assigned, but the emails failed: {exc}"


def cancel_substitution(actor, sub_id, subject_id=None):
    supabase.table("substitutions").delete().eq("sub_id", sub_id).execute()
    log_action(actor, "substitute_cancelled", "subject", subject_id, str(sub_id))


def substituted_subjects(teacher_id, on_date=None):
    """Subjects this teacher covers on the given date (default today), each with 'substitute_for' set."""
    day = str(on_date or now_ist().date())
    rows = [r for r in list_substitutions(teacher_id=teacher_id) if r["substitute_teacher_id"] == teacher_id and r["on_date"] == day]
    by_id = {s["subject_id"]: s for s in list_subjects()}
    result = []
    for row in rows:
        subject = by_id.get(row["subject_id"])
        if subject:
            result.append({**subject, "substitute_for": row["original_name"]})
    return result


# ---------------------------------------------------------------- holidays and exams
@st.cache_data(ttl=60, show_spinner=False)
def list_holidays(include_past=False):
    """Holidays and exam days, soonest first. By default only those that have not ended yet."""
    try:
        query = supabase.table("holidays").select("*").order("from_date")
        if not include_past:
            query = query.gte("to_date", now_ist().date().isoformat())
        return query.execute().data or []
    except Exception:
        return []   # the table does not exist until the migration has been run


def holiday_applies(holiday, subject):
    label = (holiday.get("batch_label") or "").strip()
    return not label or label == row_label(subject or {})


def holiday_for(subject, day=None):
    """The holiday or exam covering this subject's batch on the day (default today), or None."""
    day = str(day or now_ist().date())
    for holiday in list_holidays():
        if str(holiday["from_date"]) <= day <= str(holiday["to_date"]) and holiday_applies(holiday, subject):
            return holiday
    return None


def holidays_for_subjects(subjects, limit_days=30):
    """Upcoming holidays within limit_days that apply to at least one of the subjects."""
    from datetime import timedelta
    last = (now_ist().date() + timedelta(days=limit_days)).isoformat()
    return [
        h for h in list_holidays()
        if str(h["from_date"]) <= last and any(holiday_applies(h, s) for s in subjects)
    ]


def add_holiday(actor, title, kind, from_date, to_date, batch_label=None):
    title = (title or "").strip()
    if not title:
        raise ValueError("Enter a title.")
    if kind not in ("holiday", "exam"):
        raise ValueError("Unknown type.")
    if str(to_date) < str(from_date):
        raise ValueError("The end date must not be before the start date.")
    supabase.table("holidays").insert({
        "title": title, "kind": kind, "from_date": str(from_date), "to_date": str(to_date),
        "batch_label": batch_label or None, "created_by": actor,
    }).execute()
    log_action(actor, "holiday_added", "holiday", None, f"{title} {from_date} to {to_date}")


def delete_holiday(actor, holiday_id):
    supabase.table("holidays").delete().eq("holiday_id", holiday_id).execute()
    log_action(actor, "holiday_deleted", "holiday", holiday_id, "")
