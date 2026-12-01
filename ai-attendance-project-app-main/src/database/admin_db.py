"""
Database functions for the admin system.
All data entry for students, teachers, subjects and enrollment goes through here,
and every change is written to the audit log.
"""

from datetime import timedelta

import streamlit as st

from src.database.config import supabase
from src.database.db import (
    _checked_login,
    check_pass,
    create_teacher,
    hash_pass,
)
from src.utils import admin_logic as logic
from src.utils.batch import batch_key, same_batch
from src.utils.security import encode_embedding, new_nonce
from src.utils.time_utils import now_ist

PAGE_SIZE = 1000


# ---------------------------------------------------------------- helpers
def _fetch_all(build_query):
    rows, start = [], 0
    while True:
        page = build_query().range(start, start + PAGE_SIZE - 1).execute().data or []
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
        start += PAGE_SIZE


def _blank_to_none(fields):
    return {k: (None if v in ("", None) else v) for k, v in fields.items()}


# ---------------------------------------------------------------- admin account
def admin_login_checked(username, password):
    """Returns (admin_row, error_message)."""
    return _checked_login("admins", "admin_id", username, password, "password_hash")


def change_admin_password(admin_id, current_password, new_password):
    rows = supabase.table("admins").select("password_hash").eq("admin_id", admin_id).execute().data
    if not rows or not check_pass(current_password, rows[0]["password_hash"]):
        return False
    supabase.table("admins").update({"password_hash": hash_pass(new_password)}).eq("admin_id", admin_id).execute()
    return True


# ---------------------------------------------------------------- audit log
def log_action(admin_username, action, target_type=None, target_id=None, detail=None):
    st.cache_data.clear()  # every logged action changes data, so cached lists must be reloaded
    try:
        supabase.table("admin_audit_log").insert({
            "admin_username": admin_username,
            "action": action,
            "target_type": target_type,
            "target_id": None if target_id is None else str(target_id),
            "detail": detail,
        }).execute()
    except Exception:
        pass  # an audit failure must never block the real action


def get_audit_log(limit=200):
    return (
        supabase.table("admin_audit_log").select("*").order("created_at", desc=True).limit(limit).execute().data or []
    )


# ---------------------------------------------------------------- students
STUDENT_LIST_COLUMNS = (
    "student_id, name, username, email, phone, enrollment_no, course, branch, semester, session_label, "
    "section, dob, gender, father_name, mother_name, parent_mobile, parent_email, address, is_archived, "
    "created_at"
)


@st.cache_data(ttl=60, show_spinner=False)
def list_students(include_archived=False):
    try:
        rows = _fetch_all(lambda: supabase.table("students").select(STUDENT_LIST_COLUMNS).order("name"))
    except Exception:
        # created_at may not exist on older tables
        columns = STUDENT_LIST_COLUMNS.replace(", created_at", "")
        rows = _fetch_all(lambda: supabase.table("students").select(columns).order("name"))
    return rows if include_archived else [r for r in rows if not r.get("is_archived")]


@st.cache_data(ttl=60, show_spinner=False)
def get_biometric_status():
    """{student_id: (has_face, has_voice)} without downloading the data itself."""
    rows = _fetch_all(lambda: supabase.table("students").select("student_id, face_embedding, voice_embedding"))
    return {r["student_id"]: (bool(r.get("face_embedding")), bool(r.get("voice_embedding"))) for r in rows}


@st.cache_data(ttl=60, show_spinner=False)
def taken_student_values(exclude_student_id=None):
    rows = _fetch_all(lambda: supabase.table("students").select("student_id, enrollment_no, username"))
    enrollments = {r["enrollment_no"] for r in rows if r.get("enrollment_no") and r["student_id"] != exclude_student_id}
    usernames = {r["username"] for r in rows if r.get("username") and r["student_id"] != exclude_student_id}
    return enrollments, usernames


def create_student_admin(admin_username, fields, username, pin, face_embedding=None, voice_embedding=None):
    """Creates one student. Returns the new row. Raises ValueError with a readable message on bad data."""
    row = logic.normalize_student_row(fields)
    enrollments, usernames = taken_student_values()
    problems = logic.validate_student_row(row, enrollments, usernames, username=username)
    if not pin or len(pin) < 4 or not pin.isdigit():
        problems.append("PIN must be at least 4 digits")
    if problems:
        raise ValueError("; ".join(problems))

    data = _blank_to_none(row)
    data["semester"] = int(row["semester"])
    data["username"] = username
    data["pin"] = hash_pass(pin)
    data["face_embedding"] = encode_embedding(face_embedding)
    data["voice_embedding"] = encode_embedding(voice_embedding)
    created = supabase.table("students").insert(data).execute().data[0]
    log_action(admin_username, "student_created", "student", created["student_id"], row["name"])
    return created


def update_student_admin(admin_username, student_id, fields):
    row = logic.normalize_student_row(fields)
    own = supabase.table("students").select("enrollment_no").eq("student_id", student_id).execute().data
    enrollments, _ = taken_student_values(exclude_student_id=student_id)
    problems = logic.validate_student_row(row, enrollments, own_enrollment=(own[0]["enrollment_no"] if own else None))
    if problems:
        raise ValueError("; ".join(problems))
    data = _blank_to_none(row)
    data["semester"] = int(row["semester"])
    supabase.table("students").update(data).eq("student_id", student_id).execute()
    log_action(admin_username, "student_updated", "student", student_id, row["name"])


def set_student_credentials(admin_username, student_id, username=None, pin=None):
    data = {"failed_attempts": 0, "locked_until": None}
    if username:
        _, usernames = taken_student_values(exclude_student_id=student_id)
        if username.lower() in {u.lower() for u in usernames}:
            raise ValueError("username already taken")
        data["username"] = username
    if pin:
        if len(pin) < 4 or not pin.isdigit():
            raise ValueError("PIN must be at least 4 digits")
        data["pin"] = hash_pass(pin)
    supabase.table("students").update(data).eq("student_id", student_id).execute()
    log_action(admin_username, "student_credentials_reset", "student", student_id)


def set_student_face(admin_username, student_id, embedding):
    supabase.table("students").update({"face_embedding": encode_embedding(embedding)}).eq("student_id", student_id).execute()
    log_action(admin_username, "student_face_saved", "student", student_id)


def set_student_voice(admin_username, student_id, embedding):
    supabase.table("students").update({"voice_embedding": encode_embedding(embedding)}).eq("student_id", student_id).execute()
    log_action(admin_username, "student_voice_saved", "student", student_id)


def set_student_archived(admin_username, student_id, archived):
    supabase.table("students").update({"is_archived": archived}).eq("student_id", student_id).execute()
    log_action(admin_username, "student_archived" if archived else "student_restored", "student", student_id)


def delete_student_permanently(admin_username, student_id):
    """Only allowed for students that were archived first."""
    rows = supabase.table("students").select("is_archived, name").eq("student_id", student_id).execute().data
    if not rows or not rows[0].get("is_archived"):
        raise ValueError("Archive the student first, then delete.")
    supabase.table("subject_students").delete().eq("student_id", student_id).execute()
    supabase.table("students").delete().eq("student_id", student_id).execute()
    log_action(admin_username, "student_deleted", "student", student_id, rows[0].get("name"))


def import_students(admin_username, good_rows, generate_pins=True):
    """
    Inserts validated rows. The login name is the enrollment number.
    Returns a list of credentials rows: {name, enrollment_no, username, pin}.
    """
    credentials = []
    for row in good_rows:
        data = _blank_to_none(row)
        data["semester"] = int(row["semester"])
        username = logic.default_username(row)
        pin = logic.generate_pin() if generate_pins else None
        data["username"] = username
        if pin:
            data["pin"] = hash_pass(pin)
        supabase.table("students").insert(data).execute()
        credentials.append({"name": row["name"], "enrollment_no": row["enrollment_no"], "username": username, "pin": pin or ""})
    log_action(admin_username, "students_imported", "student", None, f"{len(credentials)} rows")
    return credentials


# ---------------------------------------------------------------- teachers
@st.cache_data(ttl=60, show_spinner=False)
def list_teachers():
    return _fetch_all(lambda: supabase.table("teachers").select("teacher_id, name, username, email, mobile_number").order("name"))


def create_teacher_admin(admin_username, username, password, name, email=None, mobile_number=None):
    existing = supabase.table("teachers").select("username").eq("username", username).execute().data
    if existing:
        raise ValueError("username already taken")
    if len(password) < 6:
        raise ValueError("password must be at least 6 characters")
    created = create_teacher(username, password, name, email or None, mobile_number or None)
    log_action(admin_username, "teacher_created", "teacher", created[0]["teacher_id"] if created else None, name)
    return created


def update_teacher_admin(admin_username, teacher_id, name, username, email, mobile_number):
    clash = supabase.table("teachers").select("teacher_id").eq("username", username).execute().data
    if any(r["teacher_id"] != teacher_id for r in clash):
        raise ValueError("username already taken")
    supabase.table("teachers").update({
        "name": name, "username": username, "email": email or None, "mobile_number": mobile_number or None,
    }).eq("teacher_id", teacher_id).execute()
    log_action(admin_username, "teacher_updated", "teacher", teacher_id, name)


def reset_teacher_password(admin_username, teacher_id, new_password):
    if len(new_password) < 6:
        raise ValueError("password must be at least 6 characters")
    supabase.table("teachers").update({
        "password": hash_pass(new_password), "failed_attempts": 0, "locked_until": None,
    }).eq("teacher_id", teacher_id).execute()
    log_action(admin_username, "teacher_password_reset", "teacher", teacher_id)


def delete_teacher(admin_username, teacher_id):
    owned = supabase.table("subjects").select("subject_id").eq("teacher_id", teacher_id).limit(1).execute().data
    if owned:
        raise ValueError("This teacher still has subjects. Assign the subjects to another teacher first.")
    supabase.table("teachers").delete().eq("teacher_id", teacher_id).execute()
    log_action(admin_username, "teacher_deleted", "teacher", teacher_id)


# ---------------------------------------------------------------- subjects
@st.cache_data(ttl=60, show_spinner=False)
def list_subjects(include_archived=False):
    subjects = _fetch_all(lambda: supabase.table("subjects").select("*").order("name"))
    if not include_archived:
        subjects = [s for s in subjects if not s.get("is_archived")]
    counts = {}
    for link in _fetch_all(lambda: supabase.table("subject_students").select("subject_id")):
        counts[link["subject_id"]] = counts.get(link["subject_id"], 0) + 1
    teachers = {t["teacher_id"]: t["name"] for t in list_teachers()}
    for sub in subjects:
        sub["enrolled"] = counts.get(sub["subject_id"], 0)
        sub["teacher_name"] = teachers.get(sub.get("teacher_id"), "-")
    return subjects


def _subject_payload(subject_code, name, section, teacher_id, batch):
    data = {"subject_code": subject_code.strip(), "name": name.strip(), "section": (section or "").strip(), "teacher_id": teacher_id}
    data.update({k: batch.get(k) or None for k in ("course", "branch", "semester", "session_label")})
    if data["semester"]:
        data["semester"] = int(data["semester"])
    return data


def create_subject_admin(admin_username, subject_code, name, section, teacher_id, batch):
    if not subject_code.strip() or not name.strip():
        raise ValueError("subject code and name are required")
    clash = supabase.table("subjects").select("subject_id").eq("subject_code", subject_code.strip()).execute().data
    if clash:
        raise ValueError("subject code already exists")
    data = _subject_payload(subject_code, name, section, teacher_id, batch)
    data["qr_nonce"] = new_nonce()
    created = supabase.table("subjects").insert(data).execute().data[0]
    log_action(admin_username, "subject_created", "subject", created["subject_id"], name)
    return created


def update_subject_admin(admin_username, subject_id, subject_code, name, section, teacher_id, batch):
    clash = supabase.table("subjects").select("subject_id").eq("subject_code", subject_code.strip()).execute().data
    if any(r["subject_id"] != subject_id for r in clash):
        raise ValueError("subject code already exists")
    data = _subject_payload(subject_code, name, section, teacher_id, batch)
    supabase.table("subjects").update(data).eq("subject_id", subject_id).execute()
    log_action(admin_username, "subject_updated", "subject", subject_id, name)


def set_subject_archived(admin_username, subject_id, archived):
    supabase.table("subjects").update({"is_archived": archived}).eq("subject_id", subject_id).execute()
    log_action(admin_username, "subject_archived" if archived else "subject_restored", "subject", subject_id)


def delete_subject_permanently(admin_username, subject_id):
    """Only allowed for archived subjects. Removes enrollments, attendance logs and the subject."""
    rows = supabase.table("subjects").select("is_archived, name").eq("subject_id", subject_id).execute().data
    if not rows or not rows[0].get("is_archived"):
        raise ValueError("Archive the subject first, then delete.")
    supabase.table("subject_students").delete().eq("subject_id", subject_id).execute()
    supabase.table("attendance_logs").delete().eq("subject_id", subject_id).execute()
    try:
        supabase.table("subjects").delete().eq("subject_id", subject_id).execute()
    except Exception as exc:
        raise ValueError(f"The subject is still referenced by other data: {exc}")
    log_action(admin_username, "subject_deleted", "subject", subject_id, rows[0].get("name"))


def get_subject_students(subject_id):
    links = supabase.table("subject_students").select("student_id").eq("subject_id", subject_id).execute().data or []
    ids = [r["student_id"] for r in links]
    if not ids:
        return []
    rows = supabase.table("students").select("student_id, name, enrollment_no, course, branch, semester, session_label").in_("student_id", ids).execute().data or []
    return sorted(rows, key=lambda r: (r.get("name") or "").lower())


def enroll_students(admin_username, subject_id, student_ids):
    """Enrolls the given students, skipping those already enrolled. Returns how many were added."""
    existing = {r["student_id"] for r in supabase.table("subject_students").select("student_id").eq("subject_id", subject_id).execute().data or []}
    new_rows = [{"student_id": sid, "subject_id": subject_id} for sid in student_ids if sid not in existing]
    if new_rows:
        supabase.table("subject_students").insert(new_rows).execute()
        log_action(admin_username, "students_enrolled", "subject", subject_id, f"{len(new_rows)} students")
    return len(new_rows)


def enroll_whole_batch(admin_username, subject_id):
    """Enrolls every active student whose batch equals the subject's batch."""
    subject = supabase.table("subjects").select("*").eq("subject_id", subject_id).execute().data[0]
    ids = [s["student_id"] for s in list_students() if same_batch(s, subject)]
    return enroll_students(admin_username, subject_id, ids)


def unenroll_students(admin_username, subject_id, student_ids):
    for sid in student_ids:
        supabase.table("subject_students").delete().eq("student_id", sid).eq("subject_id", subject_id).execute()
    log_action(admin_username, "students_unenrolled", "subject", subject_id, f"{len(student_ids)} students")


# ---------------------------------------------------------------- QR enrollment (teacher and student side)
def get_subject_for_qr(subject_id):
    rows = supabase.table("subjects").select("*").eq("subject_id", subject_id).execute().data
    return rows[0] if rows else None


def rotate_subject_nonce(subject_id, teacher_id):
    """Makes every earlier QR code for this subject invalid. Only the subject's own teacher may do it."""
    nonce = new_nonce()
    updated = (
        supabase.table("subjects").update({"qr_nonce": nonce}).eq("subject_id", subject_id).eq("teacher_id", teacher_id).execute().data
    )
    return nonce if updated else None


def ensure_subject_nonce(subject_id, teacher_id):
    subject = get_subject_for_qr(subject_id)
    if subject and subject.get("teacher_id") == teacher_id and subject.get("qr_nonce"):
        return subject["qr_nonce"]
    return rotate_subject_nonce(subject_id, teacher_id)


def enroll_by_token(student_id, payload):
    """
    Server-side enrollment check for a scanned QR code.
    Returns (ok, message). Every rule is checked here, not only in the screen.
    """
    subject = get_subject_for_qr(payload.get("s"))
    if not subject or subject.get("is_archived"):
        return False, "This subject is no longer available."
    if not subject.get("qr_nonce") or subject["qr_nonce"] != payload.get("n"):
        return False, "This QR code was replaced by a newer one. Ask your teacher for the current code."
    if subject.get("teacher_id") != payload.get("t"):
        return False, "This QR code does not belong to the subject's teacher."

    student_rows = supabase.table("students").select("*").eq("student_id", student_id).execute().data
    if not student_rows or student_rows[0].get("is_archived"):
        return False, "Your account is not active."
    student = student_rows[0]
    if not same_batch(student, subject):
        return False, "This subject is not for your batch."

    already = supabase.table("subject_students").select("student_id").eq("subject_id", subject["subject_id"]).eq("student_id", student_id).execute().data
    if already:
        return False, "You are already enrolled in this subject."
    supabase.table("subject_students").insert({"student_id": student_id, "subject_id": subject["subject_id"]}).execute()
    return True, f"You are now enrolled in {subject['name']}."


# ---------------------------------------------------------------- dashboard and reports
@st.cache_data(ttl=60, show_spinner=False)
def dashboard_stats():
    students = len(list_students())
    teachers = len(list_teachers())
    subjects = len(list_subjects())
    start = now_ist().replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    todays = _fetch_all(lambda: supabase.table("attendance_logs").select("student_id, status, is_present").gte("timestamp", start))
    present = sum(1 for r in todays if r.get("status") == "present" or (not r.get("status") and r.get("is_present")))
    return {"students": students, "teachers": teachers, "subjects": subjects, "today_marked": len(todays), "today_present": present}


@st.cache_data(ttl=60, show_spinner=False)
def at_risk_rows(threshold=75):
    students = {s["student_id"]: s for s in list_students()}
    subjects = {s["subject_id"]: s for s in list_subjects()}
    links = [(r["student_id"], r["subject_id"]) for r in _fetch_all(lambda: supabase.table("subject_students").select("student_id, subject_id"))]
    logs = _fetch_all(lambda: supabase.table("attendance_logs").select("subject_id, student_id, timestamp, is_present, status"))
    rows = logic.compute_at_risk(students, subjects, links, logs, threshold)
    for row in rows:
        row["batch_key"] = batch_key(students[row["student_id"]])
        row["email"] = students[row["student_id"]].get("email")
        row["parent_email"] = students[row["student_id"]].get("parent_email")
    return rows


@st.cache_data(ttl=60, show_spinner=False)
def predicted_drop_rows(target=75):
    """Students above the target now who are likely to fall below it soon, from their recent attendance."""
    from src.utils.insights import predict_rows

    students = {s["student_id"]: s for s in list_students()}
    subjects = {s["subject_id"]: s for s in list_subjects()}
    links = [(r["student_id"], r["subject_id"]) for r in _fetch_all(lambda: supabase.table("subject_students").select("student_id, subject_id"))]
    logs = _fetch_all(lambda: supabase.table("attendance_logs").select("subject_id, student_id, timestamp, is_present, status"))
    rows = predict_rows(students, subjects, links, logs, target)
    for row in rows:
        row["batch_key"] = batch_key(students[row["student_id"]])
    return rows


@st.cache_data(ttl=60, show_spinner=False)
def late_rows(days=30):
    """Late arrivals of the last `days` days, one row per student and subject, most late classes first."""
    from collections import defaultdict
    from datetime import timedelta

    from src.utils.time_utils import now_ist

    since = (now_ist() - timedelta(days=days)).isoformat()
    try:
        logs = _fetch_all(lambda: supabase.table("attendance_logs").select("student_id, subject_id, timestamp, late_minutes").not_.is_("late_minutes", "null").gte("timestamp", since))
    except Exception:
        return []   # the column does not exist until the migration has been run
    students = {s["student_id"]: s for s in list_students()}
    subjects = {s["subject_id"]: s for s in list_subjects()}
    grouped = defaultdict(list)
    for log in logs:
        grouped[(log["student_id"], log["subject_id"])].append(log)
    rows = []
    for (student_id, subject_id), items in grouped.items():
        student, subject = students.get(student_id), subjects.get(subject_id)
        if not student or not subject:
            continue
        known = [x["late_minutes"] for x in items if x["late_minutes"]]
        rows.append({
            "name": student["name"], "enrollment": student.get("enrollment_no") or "", "subject": subject["name"],
            "times": len(items), "avg_minutes": round(sum(known) / len(known)) if known else None,
            "last": max(str(x["timestamp"])[:10] for x in items),
        })
    rows.sort(key=lambda r: (-r["times"], r["name"].lower()))
    return rows


@st.cache_data(ttl=60, show_spinner=False)
def eligibility_rows(batch=None, target=75):
    """
    One row per student: overall attendance across all subjects, one column per subject, and Eligible / Not eligible.
    batch: a batch_key to filter by, or None for every active student.
    """
    from collections import defaultdict

    from src.utils.attendance_calendar import percentage, student_summary
    from src.utils.batch import row_label

    students = [s for s in list_students() if batch is None or batch_key(s) == batch]
    ids = {s["student_id"] for s in students}
    subjects = {s["subject_id"]: s for s in list_subjects()}
    links = [(r["student_id"], r["subject_id"]) for r in _fetch_all(lambda: supabase.table("subject_students").select("student_id, subject_id")) if r["student_id"] in ids]
    logs = _fetch_all(lambda: supabase.table("attendance_logs").select("subject_id, student_id, timestamp, is_present, status"))

    by_pair = defaultdict(list)
    for log in logs:
        if log["student_id"] in ids:
            by_pair[(log["student_id"], log["subject_id"])].append(log)
    enrolled = defaultdict(list)
    for student_id, subject_id in links:
        if subject_id in subjects:
            enrolled[student_id].append(subject_id)

    subject_names = sorted({subjects[sub]["name"] for subs in enrolled.values() for sub in subs})
    rows = []
    for student in sorted(students, key=lambda s: (s.get("name") or "").lower()):
        attended = sessions = leave = 0
        per_subject = {}
        for subject_id in enrolled.get(student["student_id"], []):
            a, n, l, percent = student_summary(by_pair.get((student["student_id"], subject_id), []))
            attended, sessions, leave = attended + a, sessions + n, leave + l
            per_subject[subjects[subject_id]["name"]] = percent
        overall = percentage(attended, sessions, leave)
        row = {
            "Name": student.get("name", ""),
            "Enrollment": student.get("enrollment_no") or "",
            "Batch": row_label(student),
            "Overall %": overall,
        }
        for name in subject_names:
            row[name] = per_subject.get(name)
        row["Status"] = "No classes yet" if overall is None else ("Eligible" if overall >= target else "Not eligible")
        rows.append(row)
    return rows, subject_names


@st.cache_data(ttl=60, show_spinner=False)
def student_subject_percentages(student_ids=None):
    """{student_id: [(subject_name, percent_or_None, classes, attended)]} for parent summaries."""
    students = {s["student_id"]: s for s in list_students() if student_ids is None or s["student_id"] in student_ids}
    subjects = {s["subject_id"]: s for s in list_subjects()}
    links = [(r["student_id"], r["subject_id"]) for r in _fetch_all(lambda: supabase.table("subject_students").select("student_id, subject_id"))]
    logs = _fetch_all(lambda: supabase.table("attendance_logs").select("subject_id, student_id, timestamp, is_present, status"))

    from collections import defaultdict
    from src.utils.attendance_calendar import student_percentage

    by_pair = defaultdict(list)
    for log in logs:
        by_pair[(log["student_id"], log["subject_id"])].append(log)
    result = defaultdict(list)
    for sid, sub_id in links:
        if sid in students and sub_id in subjects:
            percent, classes, attended = student_percentage(by_pair.get((sid, sub_id), []))
            result[sid].append((subjects[sub_id]["name"], percent, classes, attended))
    return students, result


def promote_batch(admin_username, course, branch, semester, session_label, max_semester):
    """
    Moves every student of the batch to the next semester and archives the subjects of the old semester.
    Students past max_semester are archived (course finished). Returns (promoted, finished, subjects_archived).
    """
    key = batch_key({"course": course, "branch": branch, "semester": semester, "session_label": session_label})
    promoted = finished = 0
    for student in list_students():
        if batch_key(student) != key:
            continue
        if int(semester) >= int(max_semester):
            supabase.table("students").update({"is_archived": True}).eq("student_id", student["student_id"]).execute()
            finished += 1
        else:
            supabase.table("students").update({"semester": int(semester) + 1}).eq("student_id", student["student_id"]).execute()
            promoted += 1
    archived_subjects = 0
    for subject in list_subjects():
        if batch_key(subject) == key:
            supabase.table("subjects").update({"is_archived": True}).eq("subject_id", subject["subject_id"]).execute()
            archived_subjects += 1
    log_action(admin_username, "batch_promoted", "batch", None, f"{course}/{branch} sem {semester} {session_label}: {promoted} promoted, {finished} finished")
    return promoted, finished, archived_subjects


# ---------------------------------------------------------------- settings
def get_setting(key, default=""):
    rows = supabase.table("admin_settings").select("setting_value").eq("setting_key", key).execute().data
    return rows[0]["setting_value"] if rows else default


def set_setting(admin_username, key, value):
    supabase.table("admin_settings").upsert({"setting_key": key, "setting_value": value}).execute()
    log_action(admin_username, "setting_changed", "setting", key, value)


@st.cache_data(ttl=60, show_spinner=False)
def allowed_networks():
    networks, _ = logic.parse_networks(get_setting("allowed_networks", ""))
    return networks


# ---------------------------------------------------------------- device events
def log_device_event(student_id, event_type, device_id, ip_address):
    try:
        supabase.table("device_events").insert({
            "student_id": student_id, "event_type": event_type, "device_id": device_id, "ip_address": ip_address,
        }).execute()
    except Exception:
        pass


@st.cache_data(ttl=60, show_spinner=False)
def get_suspicious_devices(hours=24, student_ids=None):
    since = (now_ist() - timedelta(hours=hours)).isoformat()
    events = _fetch_all(lambda: supabase.table("device_events").select("student_id, device_id, ip_address, created_at").gte("created_at", since))
    found = logic.suspicious_devices(events)
    if student_ids is not None:
        wanted = set(student_ids)
        found = {d: [s for s in ids if s in wanted] for d, ids in found.items()}
        found = {d: ids for d, ids in found.items() if len(ids) >= 2}
    return found
