"""
Pure logic for the admin system (no database or Streamlit calls), so it can be tested alone.
"""

import ipaddress
import re
import secrets
from collections import defaultdict
from datetime import date

from src.utils.attendance_calendar import student_percentage

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?\d[\d\s-]{6,14}$")
SESSION_RE = re.compile(r"^(\d{4})-(\d{4})$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{2,30}$")
GENDERS = ("Male", "Female", "Other")

STUDENT_COLUMNS = [
    "name", "enrollment_no", "course", "branch", "semester", "session_label", "section",
    "dob", "gender", "phone", "email", "father_name", "mother_name",
    "parent_mobile", "parent_email", "address",
]
REQUIRED_STUDENT_FIELDS = ("name", "enrollment_no", "course", "semester", "session_label")

# Accepted spreadsheet headers (lower case) mapped to column names
HEADER_ALIASES = {
    "name": "name", "student name": "name", "full name": "name",
    "enrollment no": "enrollment_no", "enrollment_no": "enrollment_no", "enrollment number": "enrollment_no",
    "roll no": "enrollment_no", "enrolment no": "enrollment_no",
    "course": "course", "branch": "branch", "specialization": "branch",
    "semester": "semester", "sem": "semester",
    "session": "session_label", "session_label": "session_label", "batch session": "session_label",
    "section": "section", "dob": "dob", "date of birth": "dob", "gender": "gender",
    "phone": "phone", "mobile": "phone", "mobile number": "phone", "mobile_number": "phone",
    "email": "email", "email id": "email",
    "father name": "father_name", "father_name": "father_name",
    "mother name": "mother_name", "mother_name": "mother_name",
    "parent mobile": "parent_mobile", "parent_mobile": "parent_mobile", "parent phone": "parent_mobile",
    "parent email": "parent_email", "parent_email": "parent_email",
    "address": "address",
}


def clean(value):
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() in ("nan", "none", "nat") else text


def normalize_student_row(raw):
    """Turns a dict with free-form header names into a dict with database column names."""
    row = {}
    for key, value in raw.items():
        column = HEADER_ALIASES.get(str(key).strip().lower())
        if column:
            row[column] = clean(value)
    for column in STUDENT_COLUMNS:
        row.setdefault(column, "")
    if row["semester"]:
        try:
            row["semester"] = str(int(float(row["semester"])))
        except ValueError:
            pass
    if row["dob"]:
        row["dob"] = row["dob"][:10]
    if row["gender"]:
        row["gender"] = row["gender"].capitalize()
    return row


def validate_student_row(row, taken_enrollments=(), taken_usernames=(), username=None, own_enrollment=None):
    """
    Returns a list of readable problems (empty when the row is fine).
    taken_* are sets of values already used by other students.
    """
    problems = []
    for field in REQUIRED_STUDENT_FIELDS:
        if not clean(row.get(field)):
            problems.append(f"{field.replace('_', ' ')} is required")

    enrollment = clean(row.get("enrollment_no"))
    if enrollment and enrollment.lower() != (own_enrollment or "").lower():
        if enrollment.lower() in {e.lower() for e in taken_enrollments}:
            problems.append("enrollment number already exists")

    semester = clean(row.get("semester"))
    if semester:
        if not semester.isdigit() or not 1 <= int(semester) <= 12:
            problems.append("semester must be a number from 1 to 12")

    session_label = clean(row.get("session_label"))
    if session_label:
        match = SESSION_RE.match(session_label)
        if not match or int(match.group(2)) <= int(match.group(1)):
            problems.append("session must look like 2024-2027")

    for field, label in (("email", "email"), ("parent_email", "parent email")):
        value = clean(row.get(field))
        if value and not EMAIL_RE.match(value):
            problems.append(f"{label} is not valid")

    for field, label in (("phone", "mobile number"), ("parent_mobile", "parent mobile")):
        value = clean(row.get(field))
        if value and not PHONE_RE.match(value):
            problems.append(f"{label} is not valid")

    gender = clean(row.get("gender"))
    if gender and gender not in GENDERS:
        problems.append("gender must be Male, Female or Other")

    dob = clean(row.get("dob"))
    if dob:
        try:
            parsed = date.fromisoformat(dob)
            if parsed >= date.today():
                problems.append("date of birth must be in the past")
        except ValueError:
            problems.append("date of birth must look like 2005-08-21")

    if username:
        if not USERNAME_RE.match(username):
            problems.append("username must be 2 to 30 letters, digits, dot, dash or underscore")
        elif username.lower() in {u.lower() for u in taken_usernames}:
            problems.append("username already taken")

    return problems


def validate_import(rows, existing_enrollments, existing_usernames):
    """
    Checks every row of a bulk import, including duplicates inside the file.
    Returns (good_rows, report) where report is a list of {row, name, problems}.
    """
    seen_enrollments = set()
    taken_enrollments = {e.lower() for e in existing_enrollments if e}
    taken_usernames = {u.lower() for u in existing_usernames if u}
    good, report = [], []

    for index, raw in enumerate(rows, start=2):  # row 1 of the sheet is the header
        row = normalize_student_row(raw)
        username = default_username(row)
        problems = validate_student_row(row, taken_enrollments | seen_enrollments, taken_usernames, username=username)
        enrollment = row["enrollment_no"].lower()
        if enrollment:
            seen_enrollments.add(enrollment)
        if problems:
            report.append({"row": index, "name": row["name"], "problems": problems})
        else:
            good.append(row)
            taken_usernames.add(username.lower())
    return good, report


def default_username(row):
    """Login name used when the admin does not pick one: the enrollment number."""
    return re.sub(r"[^A-Za-z0-9_.-]", "", clean(row.get("enrollment_no"))).lower()


def generate_pin(length=6):
    return "".join(secrets.choice("0123456789") for _ in range(length))


# ---------------------------------------------------------------- network rules
def parse_networks(text):
    """Parses comma or line separated CIDR ranges / addresses. Returns (networks, bad_entries)."""
    networks, bad = [], []
    for part in re.split(r"[,\n;]+", text or ""):
        part = part.strip()
        if not part:
            continue
        try:
            networks.append(ipaddress.ip_network(part, strict=False))
        except ValueError:
            bad.append(part)
    return networks, bad


def ip_allowed(ip, networks):
    """No rules means everything is allowed. With rules, an unknown IP is not allowed."""
    if not networks:
        return True
    try:
        address = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return False
    return any(address in network for network in networks)


# ---------------------------------------------------------------- proxy detection
def suspicious_devices(events, min_students=2):
    """
    events: rows with device_id and student_id.
    Returns {device_id: sorted list of student_ids} for devices used by several students.
    """
    by_device = defaultdict(set)
    for event in events:
        if event.get("device_id") and event.get("student_id") is not None:
            by_device[event["device_id"]].add(event["student_id"])
    return {d: sorted(ids) for d, ids in by_device.items() if len(ids) >= min_students}


# ---------------------------------------------------------------- attendance risk
def compute_at_risk(students, subjects, links, logs, threshold=75):
    """
    students: {student_id: row}; subjects: {subject_id: row}
    links: list of (student_id, subject_id); logs: list of attendance log rows.
    Returns rows below the threshold, lowest first:
    {student_id, name, subject_id, subject, percent, classes, attended}.
    """
    logs_by_pair = defaultdict(list)
    for log in logs:
        logs_by_pair[(log["student_id"], log["subject_id"])].append(log)

    rows = []
    for student_id, subject_id in links:
        student, subject = students.get(student_id), subjects.get(subject_id)
        if not student or not subject:
            continue
        percent, classes, attended = student_percentage(logs_by_pair.get((student_id, subject_id), []))
        if percent is not None and percent < threshold:
            rows.append({
                "student_id": student_id,
                "name": student.get("name", ""),
                "subject_id": subject_id,
                "subject": subject.get("name", ""),
                "percent": percent,
                "classes": classes,
                "attended": attended,
            })
    return sorted(rows, key=lambda r: (r["percent"], r["name"]))
