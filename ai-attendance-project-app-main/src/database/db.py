import bcrypt
import streamlit as st
import time
from datetime import datetime, timezone, timedelta
from src.database.config import supabase
from src.utils.security import (
    lock_state,
    lock_message,
    next_failure_state,
    encode_embedding,
    decode_embedding,
)

def hash_pass(pwd):
    return bcrypt.hashpw(pwd.encode(), bcrypt.gensalt()).decode()

def check_pass(pwd, hashed):
    return bcrypt.checkpw(pwd.encode(), hashed.encode())


def check_teacher_exists(username):
    # Check for unique username, returns false when username is already taken
    with st.spinner("🔍 Checking username availability..."):
        response = supabase.table("teachers").select("username").eq("username", username).execute()
    return len(response.data) > 0 


def create_teacher(username, password, name, email=None, mobile_number=None):
    with st.spinner("📝 Registering teacher profile..."):
        data = { "username" : username, "password": hash_pass(password), "name": name}
        if email:
            data["email"] = email
        if mobile_number:
            data["mobile_number"] = mobile_number
        response = supabase.table("teachers").insert(data).execute()
    return response.data


def _checked_login(table, id_column, username, secret, secret_column, columns="*"):
    """
    Shared login check with lockout.
    Returns (row, error_message). Exactly one of them is None.
    """
    try:
        response = supabase.table(table).select(columns).eq("username", username).execute()
    except Exception:
        response = supabase.table(table).select("*").eq("username", username).execute()
    if not response.data:
        return None, "Incorrect username or password."

    row = response.data[0]
    locked, seconds_left = lock_state(row.get("locked_until"))
    if locked:
        return None, lock_message(seconds_left)

    stored = row.get(secret_column)
    if stored and check_pass(secret, stored):
        if row.get("failed_attempts"):
            supabase.table(table).update({"failed_attempts": 0, "locked_until": None}).eq(id_column, row[id_column]).execute()
        return row, None

    attempts, locked_until = next_failure_state(row.get("failed_attempts"))
    supabase.table(table).update({"failed_attempts": attempts, "locked_until": locked_until}).eq(id_column, row[id_column]).execute()
    if locked_until:
        return None, lock_message(int(locked_until - time.time()))
    return None, "Incorrect username or password."


def teacher_login_checked(username, password):
    """Returns (teacher_row, error_message)."""
    with st.spinner("Authenticating credentials..."):
        return _checked_login(
            "teachers", "teacher_id", username, password, "password",
            columns="teacher_id,name,username,email,mobile_number,password,failed_attempts,locked_until",
        )


def teacher_login(username, password):
    teacher, _ = teacher_login_checked(username, password)
    return teacher


def _select_all(table, page_size=1000):
    """Reads a whole table page by page (the API returns at most 1000 rows per request)."""
    rows, start = [], 0
    while True:
        chunk = supabase.table(table).select("*").range(start, start + page_size - 1).execute().data
        rows.extend(chunk)
        if len(chunk) < page_size:
            return rows
        start += page_size


def _with_decoded_biometrics(row):
    """Turns stored (possibly encrypted) face and voice data back into plain lists."""
    row = dict(row)
    for column in ("face_embedding", "voice_embedding"):
        try:
            row[column] = decode_embedding(row.get(column))
        except Exception:
            row[column] = None
    return row


def get_all_students():
    max_retries = 3
    for i in range(max_retries):
        try:
            with st.spinner("👥 Fetching student registry..."):
                response = _select_all("students")
            return [_with_decoded_biometrics(row) for row in response if not row.get("is_archived")]
        except Exception as e:
            if i < max_retries - 1:
                time.sleep(1)
                continue
            else:
                st.toast("Network slow, please try again.")
                return []

def create_student(new_name, face_embedding=None, voice_embedding=None, email=None, phone=None, username=None, pin=None):
    with st.spinner("➕ Creating student profile..."):
        data = {'name': new_name, 'face_embedding': encode_embedding(face_embedding), "voice_embedding": encode_embedding(voice_embedding)}
        if email:
            data['email'] = email
        if phone:
            data['phone'] = phone
        if username:
            data['username'] = username
        if pin:
            data['pin'] = hash_pass(pin)
        response = supabase.table('students').insert(data).execute()
    return response.data


def check_student_username_exists(username):
    response = supabase.table("students").select("username").eq("username", username).execute()
    return len(response.data) > 0


def student_pin_login_checked(username, pin):
    """Returns (student_row, error_message)."""
    student, error = _checked_login("students", "student_id", username, pin, "pin")
    if student and student.get("is_archived"):
        return None, "This account is not active. Please contact the college office."
    if student:
        student = _with_decoded_biometrics(student)
    return student, error


def student_pin_login(username, pin):
    student, _ = student_pin_login_checked(username, pin)
    return student


def update_student_pin(student_id, current_pin, new_pin):
    """
    Verifies the student's current PIN, then updates it. Returns True on
    success, False if the current PIN is wrong or no PIN is set yet.
    """
    response = supabase.table("students").select("pin").eq("student_id", student_id).execute()
    if not response.data or not response.data[0].get("pin"):
        return False

    stored_hash = response.data[0]["pin"]
    if not check_pass(current_pin, stored_hash):
        return False

    supabase.table("students").update({"pin": hash_pass(new_pin)}).eq("student_id", student_id).execute()
    return True


def update_student_face_embedding(student_id, face_embedding):
    with st.spinner("🔄 Updating your face data..."):
        response = supabase.table("students").update({"face_embedding": encode_embedding(face_embedding)}).eq("student_id", student_id).execute()
    return response.data


def create_subject(subject_code, name, section, teacher_id, batch=None):
    """batch is an optional dict with course, branch, semester and session_label."""
    with st.spinner("📚 Creating new subject..."):
        data = {"subject_code": subject_code, "name": name, "section": section, "teacher_id": teacher_id}
        if batch:
            data.update({k: batch.get(k) for k in ("course", "branch", "semester", "session_label")})
        response = supabase.table("subjects").insert(data).execute()
    return response.data


def get_teacher_subjects(teacher_id):
    response = (
        supabase
        .table("subjects")
        .select(
            "*, subject_students(count), attendance_logs(timestamp)"
        )
        .eq("teacher_id", teacher_id)
        .eq("is_archived", False)
        .execute()
    )

    subjects = response.data

    if subjects:
        for sub in subjects:
            student_data = sub.get("subject_students", [])
            sub["total_students"] = (
                student_data[0].get("count", 0)
                if student_data
                else 0
            )

            attendance = sub.get("attendance_logs", [])

            unique_sessions = (
                len(set(log["timestamp"] for log in attendance))
                if attendance
                else 0
            )

            sub["total_classes"] = unique_sessions

            # Cleanup
            sub.pop("subject_students", None)
            sub.pop("attendance_logs", None)

    return subjects


def enroll_student_to_subject(student_id, subject_id):
    with st.spinner("✍️ Enrolling student to subject..."):
        data = {'student_id': student_id, "subject_id": subject_id}
        response = supabase.table('subject_students').insert(data).execute()
    st.cache_data.clear()
    return response.data


def unenroll_student_to_subject(student_id, subject_id):
    with st.spinner("🗑️ Unenrolling student..."):
        response = supabase.table('subject_students').delete().eq('student_id', student_id).eq('subject_id', subject_id).execute()
    st.cache_data.clear()
    return response.data


@st.cache_data(ttl=30, show_spinner=False)
def get_student_subjects(student_id):
    with st.spinner("📖 Loading student subjects..."):
        response = supabase.table('subject_students').select('*, subjects(*)').eq('student_id', student_id).execute()
    return response.data

@st.cache_data(ttl=30, show_spinner=False)
def get_student_attendance(student_id):
    with st.spinner("📊 Fetching attendance history..."):
        response = (
            supabase
            .table('attendance_logs')
            .select('*, subjects(*)')
            .eq('student_id', student_id)
            .execute()
        )
    return response.data


# The spinner is shown automatically while the cache refreshes
@st.cache_data(ttl=30, show_spinner="📊 Syncing attendance records...")
def get_attendance_for_teacher(teacher_id):
    response = supabase.table('attendance_logs')\
        .select("*, subjects!inner(*)")\
        .eq('subjects.teacher_id', teacher_id)\
        .execute()

    return response.data


def create_attendance(logs):
    with st.spinner("💾 Saving logs to database..."):
        response = supabase.table('attendance_logs').insert(logs).execute()
    st.cache_data.clear()
    return response.data





def can_edit_attendance_log(log_timestamp_str):
    """
    Returns True if attendance timestamp is within 24 hours.
    """
    if not log_timestamp_str:
        return False
        
    log_time = datetime.fromisoformat(log_timestamp_str.replace('Z', '+00:00'))
    current_time = datetime.now(timezone.utc)
    time_diff = current_time - log_time
    
    return time_diff <= timedelta(hours=24)


def update_teacher_profile(teacher_id, name, username=None):
    data = {"name": name}
    if username:
        data["username"] = username
    response = supabase.table("teachers").update(data).eq("teacher_id", teacher_id).execute()
    return response.data


def update_teacher_password(teacher_id, current_password, new_password):
    """
    Verifies the current password, then updates it to the new one.
    Returns True on success, False if the current password is wrong
    or the teacher can't be found.
    """
    response = supabase.table("teachers").select("password").eq("teacher_id", teacher_id).execute()
    if not response.data:
        return False

    stored_hash = response.data[0]["password"]
    if not check_pass(current_password, stored_hash):
        return False

    with st.spinner("🔑 Updating password..."):
        supabase.table("teachers").update({"password": hash_pass(new_password)}).eq("teacher_id", teacher_id).execute()
    return True


def update_attendance_status(log_id, new_status, log_timestamp_str):
    if not can_edit_attendance_log(log_timestamp_str):
        st.error("Time limit expired! You cannot edit attendance after 24 hours.")
        return None
        
    with st.spinner("🔄 Updating attendance status..."):
        data = {"status": new_status}
        response = supabase.table("attendance_logs").update(data).eq("id", log_id).execute()
        
    st.cache_data.clear()
    return response.data
def update_student_profile(student_id, name, email=None, phone=None):
    data = {"name": name}
    if email:
        data["email"] = email
    if phone:
        data["phone"] = phone
        
    response = supabase.table("students").update(data).eq("student_id", student_id).execute()
    return response.data

def get_students_by_ids(student_ids):
    """Returns student rows (student_id, name, email) for the given ids."""
    if not student_ids:
        return []
    response = (
        supabase
        .table("students")
        .select("student_id, name, email")
        .in_("student_id", list(student_ids))
        .execute()
    )
    return response.data


def get_subject_name(subject_id):
    """Returns the subject name for the given subject id, or an empty string."""
    response = supabase.table("subjects").select("name").eq("subject_id", subject_id).execute()
    return response.data[0]["name"] if response.data else ""

PROFILE_COLUMNS = (
    "student_id, name, username, email, phone, enrollment_no, course, branch, semester, session_label, "
    "section, dob, gender, father_name, mother_name, parent_mobile, parent_email, address"
)


def get_student_profile(student_id):
    """Fresh profile row for the read-only profile page (no biometric data)."""
    response = supabase.table("students").select(PROFILE_COLUMNS).eq("student_id", student_id).execute()
    return response.data[0] if response.data else None
