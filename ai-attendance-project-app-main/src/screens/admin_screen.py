"""
Admin portal: the college office manages students, teachers, subjects and enrollment here.
"""

import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image

from src.components.dashboard_layout import greeting_card, sidebar_nav, stat_tiles
from src.components.page_footer import footer_dashboard
from src.components.calendar_notices import holiday_notice
from src.components.substitute_notices import substitute_notice
from src.components.substitute_ui import substitute_panel
from src.components.table_ui import render_table
from src.components.header import header_dashboard
from src.database import admin_db as db
from src.database import schedule_db as sdb
from src.pipelines.face_pipeline import get_face_embeddings
from src.pipelines.voice_pipeline import get_voice_embedding
from src.ui.base_layout import style_background_dashboard, style_base_layout
from src.ui.theme import apply_theme
from src.utils import admin_logic as logic
from src.utils.attendance_alerts import send_low_attendance_email
from src.utils.export_utils import XLSX_MIME, export_buttons, frame_to_excel
from src.utils.batch import batch_key, batch_label, row_label, same_batch
from src.utils.id_card_pdf import build_id_card_pdf
from src.utils.parent_mail import send_weekly_summary
from src.utils.security import client_ip, session_expired
from src.utils import timetable as tt
from src.utils.titles import NONE as NO_TITLE, TITLES, split_title, with_title
from src.utils.time_utils import now_ist

TARGET = 75


# ---------------------------------------------------------------- entry point
def admin_screen():
    style_background_dashboard()
    style_base_layout()
    apply_theme()

    admin = st.session_state.get("admin_data")
    if not admin:
        _login()
        return

    if session_expired("admin"):
        from src.utils.session_persist import forget
        forget()
        for key in ("admin_data", "is_logged_in", "admin_page"):
            st.session_state.pop(key, None)
        st.session_state["idle_logout_notice"] = True
        st.rerun()

    page = sidebar_nav(
        [
            ("dashboard", "Dashboard", ":material/dashboard:"),
            ("students", "Students", ":material/school:"),
            ("teachers", "Teachers", ":material/co_present:"),
            ("subjects", "Subjects", ":material/book_ribbon:"),
            ("timetable", "Timetable", ":material/calendar_view_week:"),
            ("calendar", "Holidays & Exams", ":material/event:"),
            ("reports", "Reports & Alerts", ":material/monitoring:"),
            ("suspicious", "Suspicious Logins", ":material/gpp_maybe:"),
            ("settings", "Settings", ":material/settings:"),
            ("audit", "Audit log", ":material/history:"),
        ],
        "admin_page",
        "admin_data",
        "dashboard",
    )
    pages = {
        "dashboard": _page_dashboard,
        "students": _page_students,
        "teachers": _page_teachers,
        "subjects": _page_subjects,
        "timetable": _page_timetable,
        "calendar": _page_calendar,
        "reports": _page_reports,
        "suspicious": _page_suspicious,
        "settings": _page_settings,
        "audit": _page_audit,
    }
    pages[page](admin)
    footer_dashboard()


def _login():
    left, right = st.columns([3, 1], vertical_alignment="center")
    with left:
        header_dashboard()
    with right:
        if st.button("Back", key="admin_back_btn", width="stretch"):
            st.session_state["login_type"] = None
            st.rerun()

    if st.session_state.pop("idle_logout_notice", False):
        st.warning("You were signed out because of inactivity.")

    with st.container(key="loginbox"):
        st.markdown('<div class="page-hero"><h1>Admin login</h1><p>College office access</p></div>', unsafe_allow_html=True)
        username = st.text_input("Username", key="admin_login_user")
        password = st.text_input("Password", type="password", key="admin_login_pass")
        if st.button("Login", type="primary", icon=":material/passkey:", shortcut="control+enter", width="stretch", key="admin_login_btn"):
            if not username or not password:
                st.error("Please enter your username and password.")
            else:
                with st.spinner("Verifying credentials..."):
                    admin, error = db.admin_login_checked(username.strip(), password)
                if admin:
                    st.session_state.admin_data = admin
                    st.session_state.is_logged_in = True
                    st.session_state.user_role = "admin"
                    db.log_action(admin["username"], "admin_login", "admin", admin["admin_id"], f"ip {client_ip() or 'unknown'}")
                    st.rerun()
                else:
                    st.error(error)
    footer_dashboard()


# ---------------------------------------------------------------- shared helpers
def _title(text, subtitle=""):
    st.markdown(f'<div class="page-hero"><h1>{text}</h1><p>{subtitle}</p></div>', unsafe_allow_html=True)


def _batch_inputs(prefix, defaults=None):
    """Course, branch, semester and session inputs. Returns a dict."""
    defaults = defaults or {}
    c1, c2, c3, c4 = st.columns(4)
    course = c1.text_input("Course", value=defaults.get("course") or "", placeholder="BCA", key=f"{prefix}_course")
    branch = c2.text_input("Branch / specialization", value=defaults.get("branch") or "", placeholder="AI&ML", key=f"{prefix}_branch")
    semester = c3.number_input("Semester", 1, 12, int(defaults.get("semester") or 1), key=f"{prefix}_sem")
    session_label = c4.text_input("Session", value=defaults.get("session_label") or "", placeholder="2024-2027", key=f"{prefix}_session")
    return {"course": course.strip(), "branch": branch.strip(), "semester": int(semester), "session_label": session_label.strip()}


def _capture_face(prefix):
    """
    Three camera shots in a row. Returns (averaged_embedding_or_None, message).
    More than one angle makes later recognition more reliable.
    """
    st.caption("Take up to 3 photos with slightly different angles. At least one clear photo is needed.")
    cols = st.columns(3)
    encodings = []
    for i, col in enumerate(cols, start=1):
        with col:
            photo = st.camera_input(f"Photo {i}", key=f"{prefix}_face_{i}")
            if photo:
                found = get_face_embeddings(np.array(Image.open(photo).convert("RGB")))
                if len(found) == 1:
                    encodings.append(found[0])
                elif not found:
                    st.warning(f"Photo {i}: no face found.")
                else:
                    st.warning(f"Photo {i}: more than one face.")
    if not encodings:
        return None, ""
    spread = max(np.linalg.norm(a - b) for a in encodings for b in encodings)
    if spread > 0.5:
        return None, "The photos look like different people. Please retake them."
    return np.mean(encodings, axis=0).tolist(), f"{len(encodings)} good photo(s) captured."


def _record_voice(prefix):
    """Returns a voice embedding or None."""
    st.caption("Ask the student to say clearly: 'I am present, my name is ...' for about 5 seconds.")
    audio = st.audio_input("Record voice", key=f"{prefix}_voice")
    if audio:
        with st.spinner("Processing voice..."):
            return get_voice_embedding(audio.read())
    return None


def _student_table(students, biometrics):
    rows = []
    for s in students:
        face, voice = biometrics.get(s["student_id"], (False, False))
        rows.append({
            "Name": s["name"],
            "Enrollment": s.get("enrollment_no") or "",
            "Batch": row_label(s),
            "Section": s.get("section") or "",
            "Phone": s.get("phone") or "",
            "Parent email": s.get("parent_email") or "",
            "Face": "yes" if face else "no",
            "Voice": "yes" if voice else "no",
            "Status": "archived" if s.get("is_archived") else "active",
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- dashboard
def _page_dashboard(admin):
    greeting_card(admin.get("name", "Administrator"), ["Admin", "College office"])
    with st.spinner("Loading numbers..."):
        stats = db.dashboard_stats()
    stat_tiles([
        {"icon": "🎓", "label": "Students", "value": stats["students"]},
        {"icon": "👩‍🏫", "label": "Teachers", "value": stats["teachers"]},
        {"icon": "📚", "label": "Active subjects", "value": stats["subjects"]},
        {"icon": "✅", "label": "Present today", "value": f"{stats['today_present']} / {stats['today_marked']}"},
    ])
    st.space()
    substitute_notice("admin")
    holiday_notice(None, 60)


# ---------------------------------------------------------------- holidays and exams
def _page_calendar(admin):
    from datetime import timedelta

    _title("Holidays & Exams", "On a holiday attendance is blocked and the classes are hidden. Exam days are only shown as a notice.")
    today = now_ist().date()
    batches = sorted({row_label(s) for s in db.list_subjects() if row_label(s)})
    st.markdown('<div class="an-sec">Add a holiday or exam</div>', unsafe_allow_html=True)
    with st.form("holiday_form", border=True):
        c1, c2 = st.columns([2, 1])
        title = c1.text_input("Title", placeholder="Diwali break, Mid-term exams ...", max_chars=80)
        kind = c2.selectbox("Type", ["Holiday", "Exam"])
        c3, c4, c5 = st.columns([1, 1, 2])
        start = c3.date_input("From", value=today)
        end = c4.date_input("To", value=today)
        scope = c5.selectbox("Applies to", ["All batches"] + batches)
        add = st.form_submit_button("Add", type="primary")
    if add:
        try:
            sdb.add_holiday(admin["username"], title, kind.lower(), start, end, None if scope == "All batches" else scope)
            st.toast("Added.")
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))

    st.markdown('<div class="an-sec">Upcoming</div>', unsafe_allow_html=True)
    rows = sdb.list_holidays()
    render_table(
        pd.DataFrame([
            {"Title": h["title"], "Type": "Exam" if h["kind"] == "exam" else "Holiday",
             "From": str(h["from_date"]), "To": str(h["to_date"]), "Batch": h.get("batch_label") or "All batches"}
            for h in rows
        ]),
        empty_text="Nothing added yet.",
    )
    if rows:
        labels = {f"{h['title']} ({h['from_date']})": h["holiday_id"] for h in rows}
        c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
        pick = c1.selectbox("Remove", list(labels), key="holiday_pick")
        if c2.button("Remove", width="stretch", key="holiday_del"):
            sdb.delete_holiday(admin["username"], labels[pick])
            st.toast("Removed.")
            st.rerun()


# ---------------------------------------------------------------- suspicious logins
def _page_suspicious(admin):
    _title("Suspicious logins", "Browsers that signed in as several different students in the last 24 hours")
    flagged = db.get_suspicious_devices(24)
    if not flagged:
        st.success("Nothing suspicious. No browser was used to sign in as several different students.")
        return
    names = {s["student_id"]: s["name"] for s in db.list_students(include_archived=True)}
    for ids in flagged.values():
        st.warning("Same browser used by: " + ", ".join(names.get(i, f"Student {i}") for i in ids))


# ---------------------------------------------------------------- students
def _page_students(admin):
    _title("Students", "Register students, set up their login, face and voice")
    tabs = st.tabs(["All students", "Add student", "Bulk import", "Promote batch"])
    with tabs[0]:
        _students_list(admin)
    with tabs[1]:
        _student_add(admin)
    with tabs[2]:
        _students_import(admin)
    with tabs[3]:
        _promote_batch(admin)


def _students_list(admin):
    include_archived = st.checkbox("Show archived students", key="stu_show_archived")
    students = db.list_students(include_archived=include_archived)
    if not students:
        st.info("No students yet. Use 'Add student' or 'Bulk import'.")
        return

    batches = sorted({row_label(s) for s in students if row_label(s)})
    f1, f2 = st.columns([2, 1])
    search = f1.text_input("Search by name or enrollment number", key="stu_search")
    batch_filter = f2.selectbox("Batch", ["All batches"] + batches, key="stu_batch_filter")

    shown = [
        s for s in students
        if (batch_filter == "All batches" or row_label(s) == batch_filter)
        and (not search or search.lower() in (s["name"] or "").lower() or search.lower() in (s.get("enrollment_no") or "").lower())
    ]
    biometrics = db.get_biometric_status()
    frame = _student_table(shown, biometrics)
    st.caption(f"{len(shown)} student(s)")
    render_table(frame)
    export_buttons(frame, "students", "Students", "stu_dl", subtitle=batch_filter)

    if not shown:
        return
    st.divider()
    by_id = {s["student_id"]: s for s in shown}
    chosen = st.selectbox(
        "Manage a student", list(by_id), key="stu_manage_pick",
        format_func=lambda i: f"{by_id[i]['name']} ({by_id[i].get('enrollment_no') or 'no enrollment no.'})",
    )
    _student_manage(admin, by_id[chosen], biometrics)


def _student_manage(admin, student, biometrics):
    sid = student["student_id"]
    has_face, has_voice = biometrics.get(sid, (False, False))
    tabs = st.tabs(["Details", "Login", "Face", "Voice", "ID card", "Account"])

    with tabs[0]:
        fields = _student_fields(f"edit_{sid}", student)
        if st.button("Save details", type="primary", key=f"save_{sid}"):
            try:
                db.update_student_admin(admin["username"], sid, fields)
                st.success("Details saved.")
                st.rerun()
            except ValueError as e:
                st.error(str(e))

    with tabs[1]:
        st.caption(f"Current username: **{student.get('username') or 'not set'}**")
        new_username = st.text_input("New username (leave empty to keep)", key=f"nu_{sid}")
        new_pin = st.text_input("New PIN (leave empty to keep)", type="password", key=f"np_{sid}")
        st.caption("Resetting also unlocks the account.")
        if st.button("Save login", type="primary", key=f"login_{sid}"):
            try:
                db.set_student_credentials(admin["username"], sid, new_username.strip() or None, new_pin or None)
                st.success("Login updated.")
            except ValueError as e:
                st.error(str(e))

    with tabs[2]:
        st.caption("Face data: " + ("saved" if has_face else "not saved yet"))
        embedding, message = _capture_face(f"facefix_{sid}")
        if message:
            st.info(message)
        if embedding and st.button("Save face data", type="primary", key=f"saveface_{sid}"):
            db.set_student_face(admin["username"], sid, embedding)
            st.cache_resource.clear()
            st.success("Face data saved.")

    with tabs[3]:
        st.caption("Voice data: " + ("saved" if has_voice else "not saved yet"))
        voice = _record_voice(f"voicefix_{sid}")
        if voice is not None and st.button("Save voice data", type="primary", key=f"savevoice_{sid}"):
            db.set_student_voice(admin["username"], sid, voice)
            st.success("Voice data saved.")

    with tabs[4]:
        st.download_button(
            "Download ID card (PDF)",
            build_id_card_pdf(student),
            f"id_card_{student.get('enrollment_no') or sid}.pdf",
            "application/pdf",
            icon=":material/badge:",
            key=f"idcard_{sid}",
        )

    with tabs[5]:
        if student.get("is_archived"):
            if st.button("Restore student", key=f"restore_{sid}"):
                db.set_student_archived(admin["username"], sid, False)
                st.rerun()
            st.warning("Deleting removes the student and all enrollments for good. Attendance history stays in the records.")
            confirm = st.checkbox("I understand, delete this student permanently", key=f"delconfirm_{sid}")
            if st.button("Delete permanently", type="primary", disabled=not confirm, key=f"del_{sid}"):
                try:
                    db.delete_student_permanently(admin["username"], sid)
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
        else:
            st.caption("An archived student cannot log in and is not matched in attendance. Nothing is deleted.")
            if st.button("Archive student", key=f"archive_{sid}"):
                db.set_student_archived(admin["username"], sid, True)
                st.rerun()


def _student_fields(prefix, defaults=None):
    """The shared student form. Returns the dict of entered values."""
    d = defaults or {}
    st.markdown("**Basic details**")
    c1, c2, c3 = st.columns(3)
    name = c1.text_input("Full name *", value=d.get("name") or "", key=f"{prefix}_name")
    enrollment = c2.text_input("Enrollment number *", value=d.get("enrollment_no") or "", key=f"{prefix}_enr")
    section = c3.text_input("Section", value=d.get("section") or "", key=f"{prefix}_section")
    c4, c5, c6 = st.columns(3)
    gender_options = ["", *logic.GENDERS]
    gender = c4.selectbox("Gender", gender_options, index=gender_options.index(d.get("gender")) if d.get("gender") in gender_options else 0, key=f"{prefix}_gender")
    dob_text = c5.text_input("Date of birth (YYYY-MM-DD)", value=str(d.get("dob") or ""), key=f"{prefix}_dob")
    phone = c6.text_input("Mobile number", value=d.get("phone") or "", key=f"{prefix}_phone")
    email = st.text_input("Email", value=d.get("email") or "", key=f"{prefix}_email")

    st.markdown("**Academic details**")
    batch = _batch_inputs(prefix, d)

    st.markdown("**Parent / guardian**")
    p1, p2 = st.columns(2)
    father = p1.text_input("Father's name", value=d.get("father_name") or "", key=f"{prefix}_father")
    mother = p2.text_input("Mother's name", value=d.get("mother_name") or "", key=f"{prefix}_mother")
    p3, p4 = st.columns(2)
    parent_mobile = p3.text_input("Parent mobile", value=d.get("parent_mobile") or "", key=f"{prefix}_pmobile")
    parent_email = p4.text_input("Parent email", value=d.get("parent_email") or "", key=f"{prefix}_pemail")
    address = st.text_area("Address", value=d.get("address") or "", key=f"{prefix}_address")

    return {
        "name": name, "enrollment_no": enrollment, "section": section, "gender": gender, "dob": dob_text,
        "phone": phone, "email": email, **batch, "father_name": father, "mother_name": mother,
        "parent_mobile": parent_mobile, "parent_email": parent_email, "address": address,
    }


def _student_add(admin):
    round_id = st.session_state.get("add_student_round", 0)
    prefix = f"add{round_id}"
    fields = _student_fields(prefix)

    st.markdown("**Login**")
    l1, l2 = st.columns(2)
    default_user = logic.default_username({"enrollment_no": fields["enrollment_no"]})
    username = l1.text_input("Username", placeholder=default_user or "Defaults to the enrollment number", key=f"{prefix}_user")
    username = username.strip() or default_user
    pin = l2.text_input("PIN (4 to 8 digits)", type="password", key=f"{prefix}_pin")

    st.markdown("**Face**")
    face, message = _capture_face(prefix)
    if message:
        st.info(message)
    st.markdown("**Voice (optional)**")
    voice = _record_voice(prefix)

    if st.button("Create student", type="primary", key=f"{prefix}_create"):
        if face is None:
            st.error("A clear face photo is required so the student can log in with FaceID.")
            return
        try:
            created = db.create_student_admin(admin["username"], fields, username, pin, face, voice)
        except ValueError as e:
            st.error(str(e))
            return
        st.cache_resource.clear()
        st.session_state["add_student_round"] = round_id + 1
        st.session_state["last_created_student"] = created
        st.rerun()

    created = st.session_state.pop("last_created_student", None)
    if created:
        st.success(f"{created['name']} was created. Share the username and PIN with the student.")


def _students_import(admin):
    st.caption("Upload a CSV or Excel file. The student's login name will be the enrollment number, and a PIN is generated for each student.")
    template = pd.DataFrame(columns=logic.STUDENT_COLUMNS)
    st.download_button("Download blank template (Excel)", frame_to_excel(template, "Students"), "students_template.xlsx", XLSX_MIME, icon=":material/table_view:", key="imp_template")

    uploaded = st.file_uploader("Student file", type=["csv", "xlsx"], key="imp_file")
    if not uploaded:
        credentials = st.session_state.get("import_credentials")
        if credentials:
            _credentials_download(credentials)
        return

    try:
        frame = pd.read_csv(uploaded, dtype=str) if uploaded.name.lower().endswith(".csv") else pd.read_excel(uploaded, dtype=str)
    except Exception as e:
        st.error(f"Could not read the file: {e}")
        return
    rows = frame.fillna("").to_dict("records")
    enrollments, usernames = db.taken_student_values()
    good, report = logic.validate_import(rows, enrollments, usernames)

    st.write(f"**{len(good)}** of **{len(rows)}** rows are ready to import.")
    if report:
        st.error(f"{len(report)} row(s) have problems and will be skipped:")
        render_table(pd.DataFrame([{"Sheet row": r["row"], "Name": r["name"], "Problems": "; ".join(r["problems"])} for r in report]))
    if good and st.button(f"Import {len(good)} students", type="primary", key="imp_go"):
        with st.spinner("Importing..."):
            credentials = db.import_students(admin["username"], good, generate_pins=True)
        st.session_state["import_credentials"] = credentials
        st.success(f"{len(credentials)} students imported. Download the login sheet below. PINs are shown only now.")
    credentials = st.session_state.get("import_credentials")
    if credentials:
        _credentials_download(credentials)
    st.info("Face and voice are added afterwards from 'All students', one student at a time.")


def _credentials_download(credentials):
    frame = pd.DataFrame(credentials)
    export_buttons(frame, "student_logins", "Student logins", "imp_creds_dl", subtitle="Private: contains PINs")
    if st.button("I saved the login sheet, clear it", key="imp_creds_clear"):
        st.session_state.pop("import_credentials", None)
        st.rerun()


def _promote_batch(admin):
    students = db.list_students()
    batches = {}
    for s in students:
        if logic.clean(s.get("course")) and s.get("semester"):
            batches.setdefault(batch_key(s), s)
    if not batches:
        st.info("No students with a batch yet.")
        return
    options = {row_label(s): s for s in batches.values()}
    chosen = options[st.selectbox("Batch to promote", list(options), key="promote_pick")]
    max_sem = st.number_input("Last semester of this course", 1, 12, 6, key="promote_max")
    st.caption(
        "Every student of this batch moves to the next semester and the subjects of the current semester are archived "
        "(their attendance history stays). If this is the last semester, students are archived instead."
    )
    confirm = st.checkbox("I confirm", key="promote_confirm")
    if st.button("Promote batch", type="primary", disabled=not confirm, key="promote_go"):
        promoted, finished, subjects = db.promote_batch(
            admin["username"], chosen["course"], chosen.get("branch"), chosen["semester"], chosen["session_label"], max_sem
        )
        st.success(f"{promoted} promoted, {finished} finished, {subjects} subject(s) archived. Create the new semester's subjects in 'Subjects'.")


# ---------------------------------------------------------------- teachers
def _page_teachers(admin):
    _title("Teachers", "Create accounts and reset passwords")
    tabs = st.tabs(["All teachers", "Add teacher"])
    with tabs[0]:
        teachers = db.list_teachers()
        if not teachers:
            st.info("No teachers yet.")
        else:
            frame = pd.DataFrame(teachers).rename(columns={"teacher_id": "ID", "name": "Name", "username": "Username", "email": "Email", "mobile_number": "Mobile"})
            render_table(frame)
            by_id = {t["teacher_id"]: t for t in teachers}
            teacher = by_id[st.selectbox(
                "Manage a teacher", list(by_id), key="tch_pick",
                format_func=lambda i: f"{by_id[i]['name']} ({by_id[i]['username']})",
            )]
            _teacher_manage(admin, teacher)
    with tabs[1]:
        t1, t2 = st.columns([1, 3])
        title = t1.selectbox("Title", TITLES, key="tch_new_title")
        name = t2.text_input("Full name *", key="tch_new_name")
        c1, c2 = st.columns(2)
        username = c1.text_input("Username *", key="tch_new_user")
        password = c2.text_input("Password * (min 6 characters)", type="password", key="tch_new_pass")
        c3, c4 = st.columns(2)
        email = c3.text_input("Email", key="tch_new_email")
        mobile = c4.text_input("Mobile", key="tch_new_mobile")
        if st.button("Create teacher", type="primary", key="tch_create"):
            if not name.strip() or not username.strip():
                st.error("Name and username are required.")
            else:
                try:
                    db.create_teacher_admin(admin["username"], username.strip(), password, with_title(title, name.strip()), email.strip(), mobile.strip())
                    st.success("Teacher created. Share the username and password with them.")
                except ValueError as e:
                    st.error(str(e))


def _teacher_manage(admin, teacher):
    tid = teacher["teacher_id"]
    tabs = st.tabs(["Details", "Reset password", "Delete"])
    with tabs[0]:
        current_title, base_name = split_title(teacher["name"])
        titles = [NO_TITLE] + TITLES
        t1, t2 = st.columns([1, 3])
        title = t1.selectbox("Title", titles, index=titles.index(current_title), key=f"tt_{tid}")
        name = t2.text_input("Full name", value=base_name, key=f"tn_{tid}")
        username = st.text_input("Username", value=teacher["username"], key=f"tu_{tid}")
        email = st.text_input("Email", value=teacher.get("email") or "", key=f"te_{tid}")
        mobile = st.text_input("Mobile", value=teacher.get("mobile_number") or "", key=f"tm_{tid}")
        if st.button("Save details", type="primary", key=f"tsave_{tid}"):
            try:
                db.update_teacher_admin(admin["username"], tid, with_title(title, name.strip()), username.strip(), email.strip(), mobile.strip())
                st.success("Saved.")
                st.rerun()
            except ValueError as e:
                st.error(str(e))
    with tabs[1]:
        new_pass = st.text_input("New password (min 6 characters)", type="password", key=f"tp_{tid}")
        if st.button("Reset password", type="primary", key=f"treset_{tid}"):
            try:
                db.reset_teacher_password(admin["username"], tid, new_pass)
                st.success("Password reset. The account is unlocked.")
            except ValueError as e:
                st.error(str(e))
    with tabs[2]:
        st.caption("A teacher who still owns subjects cannot be deleted. Assign those subjects to another teacher first.")
        confirm = st.checkbox("I understand, delete this teacher", key=f"tdc_{tid}")
        if st.button("Delete teacher", disabled=not confirm, key=f"tdel_{tid}"):
            try:
                db.delete_teacher(admin["username"], tid)
                st.rerun()
            except ValueError as e:
                st.error(str(e))


# ---------------------------------------------------------------- subjects
def _filtered_subjects(prefix):
    """Search box and archived switch, then the matching subjects."""
    c1, c2 = st.columns([3, 1.4], vertical_alignment="bottom")
    search = c1.text_input("Search subjects", key=f"{prefix}_search", placeholder="Subject name, code or teacher").strip().lower()
    only_archived = c2.checkbox("Show only archived", key=f"{prefix}_archived")
    subjects = db.list_subjects(include_archived=only_archived)
    if only_archived:
        subjects = [s for s in subjects if s.get("is_archived")]
    if search:
        subjects = [
            s for s in subjects
            if search in (s.get("name") or "").lower() or search in (s.get("subject_code") or "").lower()
            or search in (s.get("teacher_name") or "").lower()
        ]
    return subjects, only_archived, bool(search)


def _page_subjects(admin):
    _title("Subjects", "Create subjects, assign teachers and enroll students")
    teachers = db.list_teachers()
    tabs = st.tabs(["All subjects", "Add subject", "Manage a subject"])
    with tabs[0]:
        subjects, only_archived, searching = _filtered_subjects("sub_all")
        if not subjects:
            st.info("No subject matches your search." if searching else ("No archived subjects." if only_archived else "No subjects yet."))
        else:
            render_table(pd.DataFrame([{
                "Code": s["subject_code"], "Name": s["name"], "Teacher": s["teacher_name"], "Batch": row_label(s),
                "Section": s.get("section") or "", "Students": s["enrolled"], "Status": "archived" if s.get("is_archived") else "active",
            } for s in subjects]))
    with tabs[2]:
        subjects, only_archived, searching = _filtered_subjects("sub_mng")
        if not subjects:
            st.info("No subject matches your search." if searching else ("No archived subjects." if only_archived else "No subjects yet."))
        else:
            by_id = {s["subject_id"]: s for s in subjects}
            subject = by_id[st.selectbox(
                "Choose a subject", list(by_id), key="sub_pick",
                format_func=lambda i: f"{by_id[i]['name']} ({by_id[i]['subject_code']})",
            )]
            st.divider()
            _subject_manage(admin, subject, teachers)
    with tabs[1]:
        if not teachers:
            st.warning("Create a teacher first.")
            return
        code = st.text_input("Subject code *", key="sub_new_code")
        name = st.text_input("Subject name *", key="sub_new_name")
        c1, c2 = st.columns(2)
        section = c1.text_input("Section", key="sub_new_section")
        teacher_labels = {f"{t['name']} ({t['username']})": t["teacher_id"] for t in teachers}
        teacher_id = teacher_labels[c2.selectbox("Teacher *", list(teacher_labels), key="sub_new_teacher")]
        batch = _batch_inputs("sub_new")
        if st.button("Create subject", type="primary", key="sub_create"):
            batch_problems = logic.validate_student_row(
                {"name": "x", "enrollment_no": "x", "course": batch["course"], "semester": str(batch["semester"]), "session_label": batch["session_label"]}
            )
            if batch_problems:
                st.error("; ".join(batch_problems))
            else:
                try:
                    db.create_subject_admin(admin["username"], code, name, section, teacher_id, batch)
                    st.success(f"Subject created for {batch_label(**batch)}.")
                except ValueError as e:
                    st.error(str(e))


def _enrollment_tab(admin, subject):
    """Checklist of the batch's students showing who is enrolled and who is not."""
    sid = subject["subject_id"]
    if st.button("Enroll the whole batch", type="primary", icon=":material/group_add:", key=f"batch_{sid}",
                 help="Every active student with the same batch as this subject"):
        if not row_label(subject):
            st.error("This subject has no batch. Edit it first.")
        else:
            added = db.enroll_whole_batch(admin["username"], sid)
            st.success(f"{added} student(s) enrolled.")
            st.rerun()

    enrolled_ids = {r["student_id"] for r in db.get_subject_students(sid)}
    everyone = db.list_students()
    pool = everyone if st.checkbox("Also show students of other batches", key=f"oth_{sid}") else [s for s in everyone if same_batch(s, subject)]
    pool_ids = {s["student_id"] for s in pool}
    pool += [s for s in everyone if s["student_id"] in enrolled_ids and s["student_id"] not in pool_ids]

    if not pool:
        st.info("No students match this subject's batch yet.")
        return

    enrolled_here = sum(1 for s in pool if s["student_id"] in enrolled_ids)
    st.caption(f"{enrolled_here} of {len(pool)} students are enrolled.")

    f1, f2 = st.columns([2, 1.4])
    search = f1.text_input("Search", key=f"enr_search_{sid}", placeholder="Name or enrollment number")
    view = f2.radio("Show", ["All", "Not enrolled", "Enrolled"], horizontal=True, key=f"enr_view_{sid}")

    shown = [
        s for s in pool
        if (not search or search.lower() in (s["name"] or "").lower() or search.lower() in (s.get("enrollment_no") or "").lower())
        and (view == "All" or (view == "Enrolled") == (s["student_id"] in enrolled_ids))
    ]
    if not shown:
        st.caption("No students match.")
        return

    round_id = st.session_state.get(f"enr_round_{sid}", 0)
    with st.form(f"enrollform_{sid}", border=True):
        select_all = st.checkbox("Select every student shown below", key=f"enr_all_{sid}_{round_id}")
        picked = {}
        for s in shown:
            c1, c2, c3, c4 = st.columns([0.5, 3, 2, 1.6], vertical_alignment="center")
            picked[s["student_id"]] = c1.checkbox("Select", key=f"enr_{sid}_{round_id}_{s['student_id']}", label_visibility="collapsed")
            c2.markdown(f"**{s['name']}**")
            c3.caption(s.get("enrollment_no") or "-")
            is_in = s["student_id"] in enrolled_ids
            c4.markdown(
                f'<span class="an-pill an-pill-{"ok" if is_in else "warn"}">{"Enrolled" if is_in else "Not enrolled"}</span>',
                unsafe_allow_html=True,
            )
        b1, b2 = st.columns(2)
        do_enroll = b1.form_submit_button("Enroll selected", type="primary", width="stretch")
        do_remove = b2.form_submit_button("Remove selected", width="stretch")

    if do_enroll or do_remove:
        chosen = [sid_ for sid_, on in picked.items() if on or select_all]
        if not chosen:
            st.warning("Tick at least one student.")
        elif do_enroll:
            added = db.enroll_students(admin["username"], sid, [c for c in chosen if c not in enrolled_ids])
            st.session_state[f"enr_round_{sid}"] = round_id + 1
            st.toast(f"{added} student(s) enrolled.")
            st.rerun()
        else:
            gone = [c for c in chosen if c in enrolled_ids]
            if gone:
                db.unenroll_students(admin["username"], sid, gone)
            st.session_state[f"enr_round_{sid}"] = round_id + 1
            st.toast(f"{len(gone)} student(s) removed.")
            st.rerun()


def _subject_manage(admin, subject, teachers):
    sid = subject["subject_id"]
    tabs = st.tabs(["Enrolled students", "Enroll", "Edit", "Substitute", "Archive"])

    with tabs[0]:
        roster = db.get_subject_students(sid)
        st.caption(f"{len(roster)} student(s) enrolled")
        render_table(
            pd.DataFrame([{"Name": r["name"], "Enrollment": r.get("enrollment_no") or "", "Batch": row_label(r)} for r in roster]),
            empty_text="Nobody is enrolled yet. Use the Enroll tab.",
        )

    with tabs[1]:
        _enrollment_tab(admin, subject)

    with tabs[2]:
        code = st.text_input("Subject code", value=subject["subject_code"], key=f"ec_{sid}")
        name = st.text_input("Subject name", value=subject["name"], key=f"en_{sid}")
        section = st.text_input("Section", value=subject.get("section") or "", key=f"es_{sid}")
        teacher_labels = {f"{t['name']} ({t['username']})": t["teacher_id"] for t in teachers}
        current = next((label for label, tid in teacher_labels.items() if tid == subject.get("teacher_id")), None)
        keys = list(teacher_labels)
        teacher_id = teacher_labels[st.selectbox("Teacher", keys, index=keys.index(current) if current in keys else 0, key=f"et_{sid}")]
        batch = _batch_inputs(f"edit_sub_{sid}", subject)
        if st.button("Save subject", type="primary", key=f"esave_{sid}"):
            try:
                db.update_subject_admin(admin["username"], sid, code, name, section, teacher_id, batch)
                st.success("Saved.")
                st.rerun()
            except ValueError as e:
                st.error(str(e))

    with tabs[3]:
        st.caption("Hand one class to another teacher for a single day. The substitute sees it in Take Attendance that day and gets an email.")
        substitute_panel(admin["username"], subject, subject.get("teacher_id"), f"adm_sub_{sid}")

    with tabs[4]:
        if subject.get("is_archived"):
            if st.button("Restore subject", key=f"srestore_{sid}"):
                db.set_subject_archived(admin["username"], sid, False)
                st.rerun()
            st.divider()
            st.warning("Deleting removes the subject, its enrollments and ALL its attendance records for good. This cannot be undone.")
            confirm = st.checkbox("I understand, delete this subject permanently", key=f"sdelconfirm_{sid}")
            if st.button("Delete permanently", type="primary", disabled=not confirm, key=f"sdel_{sid}"):
                try:
                    db.delete_subject_permanently(admin["username"], sid)
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
        else:
            st.caption("An archived subject disappears from the teacher's lists. Attendance history is kept.")
            if st.button("Archive subject", key=f"sarch_{sid}"):
                db.set_subject_archived(admin["username"], sid, True)
                st.rerun()


# ---------------------------------------------------------------- timetable
def _page_timetable(admin):
    from datetime import time, timedelta

    _title("Timetable", "Pick a batch, set class times and rooms, and choose how long students see it")
    subjects = [s for s in db.list_subjects() if not s.get("is_archived")]
    if not subjects:
        st.info("Add subjects first.")
        return

    groups = {}
    for subject in subjects:
        groups.setdefault(row_label(subject) or "No batch set", []).append(subject)
    label = st.selectbox("Batch (course, semester, session)", sorted(groups), key="tt_batch")
    batch_subjects = sorted(groups[label], key=lambda s: s["name"])
    ids = tuple(s["subject_id"] for s in batch_subjects)
    by_id = {s["subject_id"]: s for s in batch_subjects}
    slots = sdb.list_slots(ids, all_dates=True)

    st.markdown('<div class="an-sec">Subjects and teachers of this batch</div>', unsafe_allow_html=True)
    render_table(
        pd.DataFrame([{"Subject": s["name"], "Teacher": s.get("teacher_name") or "-", "Students": s.get("enrolled", 0)} for s in batch_subjects]),
        empty_text="No subjects.",
    )

    # Visibility window: how long students and teachers see this timetable.
    today = now_ist().date()
    starts = [str(s["valid_from"]) for s in slots if s.get("valid_from")]
    ends = [str(s["valid_to"]) for s in slots if s.get("valid_to")]
    from datetime import date as _date
    default_from = _date.fromisoformat(min(starts)) if starts else today
    default_to = _date.fromisoformat(max(ends)) if ends else today + timedelta(days=183)
    st.markdown('<div class="an-sec">Visible to students and teachers</div>', unsafe_allow_html=True)
    c1, c2, c3 = st.columns([1, 1, 1.2], vertical_alignment="bottom")
    valid_from = c1.date_input("Visible from", value=default_from, key=f"tt_from_{label}")
    valid_to = c2.date_input("Visible until", value=default_to, key=f"tt_to_{label}")
    if c3.button("Apply dates to all classes of this batch", width="stretch", disabled=not slots, key=f"tt_apply_{label}"):
        try:
            sdb.set_slot_dates(admin["username"], list(ids), valid_from, valid_to)
            st.toast("Dates updated.")
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
    st.caption("A semester is usually about 6 months. After the end date the timetable disappears from the student and teacher screens.")

    st.markdown('<div class="an-sec">Weekly classes</div>', unsafe_allow_html=True)
    today_iso = today.isoformat()
    render_table(
        pd.DataFrame([
            {
                "Day": tt.WEEKDAYS[s["weekday"]],
                "Time": f"{tt.clock(s['start_time'])} - {tt.clock(s['end_time'])}",
                "Subject": by_id[s["subject_id"]]["name"],
                "Teacher": by_id[s["subject_id"]].get("teacher_name") or "-",
                "Room": s.get("room") or "",
                "Visible": f"{s.get('valid_from') or 'always'} to {s.get('valid_to') or 'always'}",
                "Status": "Live" if tt.is_active(s, today_iso) else "Not live",
            }
            for s in sorted(slots, key=lambda s: (s["weekday"], str(s["start_time"])))
        ]),
        chip_columns=["Status"],
        empty_text="No class times yet. Add the first one below.",
    )

    st.markdown('<div class="an-sec">Add a class</div>', unsafe_allow_html=True)
    options = {f"{s['name']} - {s.get('teacher_name') or 'no teacher'}": s["subject_id"] for s in batch_subjects}
    with st.form(f"tt_form_{label}", border=True):
        pick = st.selectbox("Subject (teacher is assigned automatically)", list(options))
        c1, c2, c3, c4 = st.columns([1.3, 1, 1, 1.2])
        day = c1.selectbox("Day", tt.WEEKDAYS)
        start = c2.time_input("From", value=time(10, 0), step=300)
        end = c3.time_input("To", value=time(11, 0), step=300)
        room = c4.text_input("Room (optional)")
        add = st.form_submit_button("Add class", type="primary")
    chosen = by_id[options[pick]]
    st.caption(
        f"{chosen.get('teacher_name') or 'The assigned teacher'} will see this class in My Timetable, and every student of "
        f"{label} will see it in Timetable, from {valid_from} until {valid_to}."
    )
    if add:
        try:
            sdb.add_slot(admin["username"], options[pick], tt.WEEKDAYS.index(day), start.strftime("%H:%M"), end.strftime("%H:%M"), room, valid_from, valid_to)
            st.toast("Class added.")
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))

    if slots:
        labels = {
            f"{by_id[s['subject_id']]['name']} - {tt.slot_label(s)}": s["slot_id"]
            for s in sorted(slots, key=lambda s: (s["weekday"], str(s["start_time"])))
        }
        c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
        gone = c1.selectbox("Remove a class", list(labels), key=f"tt_pick_{label}")
        if c2.button("Remove", width="stretch", key=f"tt_del_{label}"):
            sid = next(s["subject_id"] for s in slots if s["slot_id"] == labels[gone])
            sdb.delete_slot(admin["username"], labels[gone], sid)
            st.toast("Removed.")
            st.rerun()


# ---------------------------------------------------------------- reports
def _page_reports(admin):
    _title("Reports & alerts", "Low attendance, drop warnings, exam eligibility and parent summaries")
    tab_low, tab_drop, tab_late, tab_elig = st.tabs(["Low attendance", "Likely to drop", "Late arrivals", "Exam eligibility"])
    with tab_low:
        _reports_low(admin)
    with tab_drop:
        _reports_drop()
    with tab_late:
        _reports_late()
    with tab_elig:
        _reports_eligibility()


def _reports_late():
    days = st.selectbox("Period", [7, 30, 90], index=1, format_func=lambda n: f"Last {n} days", key="late_days")
    rows = db.late_rows(days)
    if not rows:
        st.success("No late arrivals in this period. Teachers mark a student as Late in Take Attendance.")
        return
    frame = pd.DataFrame([{
        "Student": r["name"], "Enrollment": r["enrollment"], "Subject": r["subject"], "Times late": r["times"],
        "Average minutes late": r["avg_minutes"] if r["avg_minutes"] is not None else "-", "Last time": r["last"],
    } for r in rows])
    render_table(frame)
    export_buttons(frame, "late_arrivals", "Late arrivals", "late_dl", subtitle=f"Last {days} days")


def _reports_drop():
    target = sdb.min_attendance()
    st.caption(
        f"Students who are at or above {target}% now, but whose last few classes would take them below {target}% "
        "within the next 8 classes. Talk to them before it happens."
    )
    with st.spinner("Checking recent attendance..."):
        rows = db.predicted_drop_rows(target)
    if not rows:
        st.success("Nobody is heading below the minimum right now.")
        return
    frame = pd.DataFrame([{
        "Student": r["name"], "Subject": r["subject"], "Now %": r["current"],
        "Expected %": r["predicted"], "Last classes %": r["recent"],
    } for r in rows])
    render_table(frame, percent_column=["Expected %", "Now %", "Last classes %"], percent_limit=target)
    export_buttons(frame, "likely_to_drop", "Likely to drop below the minimum", "drop_dl", subtitle=f"Minimum {target}%")


def _reports_eligibility():
    students = db.list_students()
    batches = {}
    for s in students:
        label = row_label(s)
        if label:
            batches[label] = batch_key(s)
    c1, c2 = st.columns([2.4, 1])
    choice = c1.selectbox("Batch", ["All students"] + sorted(batches), key="elig_batch")
    target = c2.number_input("Minimum attendance (%)", 1, 100, sdb.min_attendance(), key="elig_target")
    with st.spinner("Calculating..."):
        rows, subject_names = db.eligibility_rows(None if choice == "All students" else batches[choice], int(target))
    if not rows:
        st.info("No students found.")
        return
    frame = pd.DataFrame(rows)
    eligible = int((frame["Status"] == "Eligible").sum())
    blocked = int((frame["Status"] == "Not eligible").sum())
    m1, m2, m3 = st.columns(3)
    m1.metric("Students", len(frame))
    m2.metric("Eligible", eligible)
    m3.metric("Not eligible", blocked)
    only_blocked = st.checkbox("Show only students who are not eligible", key="elig_only")
    shown = frame[frame["Status"] == "Not eligible"] if only_blocked else frame
    render_table(shown, percent_column=["Overall %"] + subject_names, percent_limit=int(target), max_rows=500)
    export_buttons(shown, "exam_eligibility", "Exam eligibility", "elig_dl", subtitle=f"{choice} - minimum {int(target)}%")


def _reports_low(admin):
    threshold = st.slider("Attendance below (%)", 50, 90, sdb.min_attendance() if 50 <= sdb.min_attendance() <= 90 else TARGET, key="risk_threshold")
    with st.spinner("Calculating attendance..."):
        rows = db.at_risk_rows(threshold)

    if not rows:
        st.success("No student is below this attendance level.")
    else:
        frame = pd.DataFrame([{
            "Student": r["name"], "Subject": r["subject"], "Attendance %": r["percent"],
            "Attended": r["attended"], "Classes": r["classes"], "Email": r.get("email") or "", "Parent email": r.get("parent_email") or "",
        } for r in rows])
        render_table(frame, percent_column="Attendance %", percent_limit=threshold)
        export_buttons(frame, "low_attendance", "Low attendance", "risk_dl", subtitle=f"Below {threshold}%")

        st.markdown("**Send warning emails**")
        to_parents = st.checkbox("Also email the parents", value=True, key="risk_parents")
        confirm = st.checkbox(f"Send {len(rows)} warning(s)", key="risk_confirm")
        if st.button("Send warnings", type="primary", disabled=not confirm, key="risk_send"):
            sent = failed = 0
            first_error = ""
            with st.spinner("Sending emails..."):
                for r in rows:
                    targets = [r.get("email")] + ([r.get("parent_email")] if to_parents else [])
                    for address in filter(None, targets):
                        ok, error = send_low_attendance_email(address, r["name"], r["subject"], r["percent"], threshold)
                        sent += ok
                        failed += not ok
                        first_error = first_error or (error if not ok else "")
            db.log_action(admin["username"], "warning_emails_sent", "report", None, f"{sent} sent, {failed} failed")
            (st.success if not failed else st.warning)(f"{sent} email(s) sent, {failed} failed.")
            if first_error:
                st.error(f"Reason for the first failure: {first_error}")

    st.divider()
    st.markdown("#### Weekly summary for parents")
    st.caption("Sends each student's attendance in every subject to the parent email saved on the student.")
    students, percentages = db.student_subject_percentages()
    with_email = [sid for sid, s in students.items() if s.get("parent_email")]
    st.write(f"{len(with_email)} of {len(students)} students have a parent email.")
    confirm_week = st.checkbox("Send the summary to all of them", key="week_confirm")
    if st.button("Send weekly summaries", type="primary", disabled=not confirm_week or not with_email, key="week_send"):
        label = now_ist().strftime("%d %b %Y")
        sent = failed = 0
        first_error = ""
        with st.spinner("Sending emails..."):
            for sid in with_email:
                ok, error = send_weekly_summary(students[sid]["parent_email"], students[sid]["name"], percentages.get(sid, []), label)
                sent += ok
                failed += not ok
                first_error = first_error or (error if not ok else "")
        db.log_action(admin["username"], "weekly_summaries_sent", "report", None, f"{sent} sent, {failed} failed")
        (st.success if not failed else st.warning)(f"{sent} email(s) sent, {failed} failed.")
        if first_error:
            st.error(f"Reason for the first failure: {first_error}")


# ---------------------------------------------------------------- settings
def _page_settings(admin):
    _title("Settings", "Network rules, face login and your password")

    with st.container(border=True):
        st.markdown("#### Attendance network")
        st.caption(
            "Teachers can take attendance only from these networks. Leave empty to allow any network. "
            "Use addresses or ranges, one per line, like 203.0.113.25 or 192.168.1.0/24."
        )
        current_ip = client_ip()
        if current_ip:
            st.caption(f"Your current address looks like: {current_ip}")
        text = st.text_area("Allowed networks", value=db.get_setting("allowed_networks", ""), key="set_networks", height=110)
        if st.button("Save network rules", type="primary", key="set_networks_save"):
            _, bad = logic.parse_networks(text)
            if bad:
                st.error("Not valid: " + ", ".join(bad))
            else:
                db.set_setting(admin["username"], "allowed_networks", text.strip())
                st.success("Saved.")

    with st.container(border=True):
        st.markdown("#### Attendance rules")
        st.caption("The minimum is used for the planner, warnings and the exam eligibility report. The timetable rule uses the class times you set on each subject.")
        c1, c2 = st.columns(2)
        minimum = c1.number_input("Minimum attendance (%)", 1, 100, sdb.min_attendance(), key="set_min_att")
        modes = {"Off - ignore the timetable": "off", "Warn - show a warning outside class time": "warn", "Block - no attendance outside class time": "block"}
        current_mode = next((label for label, value in modes.items() if value == sdb.timetable_mode()), list(modes)[0])
        mode = c2.selectbox("Timetable rule", list(modes), index=list(modes).index(current_mode), key="set_tt_mode")
        if st.button("Save rules", type="primary", key="set_rules_save"):
            db.set_setting(admin["username"], "min_attendance", str(int(minimum)))
            db.set_setting(admin["username"], "timetable_mode", modes[mode])
            st.success("Saved.")

    with st.container(border=True):
        st.markdown("#### Face login safety check")
        st.caption("The student is asked to close their eyes or turn their head, so a photo cannot log in.")
        enabled = st.toggle("Require the extra check", value=db.get_setting("liveness_required", "1") == "1", key="set_liveness")
        if st.button("Save", key="set_liveness_save"):
            db.set_setting(admin["username"], "liveness_required", "1" if enabled else "0")
            st.success("Saved.")

    with st.container(border=True):
        st.markdown("#### Change admin password")
        current = st.text_input("Current password", type="password", key="adm_pw_cur")
        new = st.text_input("New password (min 8 characters)", type="password", key="adm_pw_new")
        confirm = st.text_input("Confirm new password", type="password", key="adm_pw_conf")
        if st.button("Update password", type="primary", key="adm_pw_go"):
            if len(new) < 8:
                st.error("The new password must have at least 8 characters.")
            elif new != confirm:
                st.error("The passwords do not match.")
            elif db.change_admin_password(admin["admin_id"], current, new):
                db.log_action(admin["username"], "admin_password_changed", "admin", admin["admin_id"])
                st.success("Password updated.")
            else:
                st.error("The current password is wrong.")


# ---------------------------------------------------------------- audit
def _page_audit(admin):
    _title("Audit log", "Every change made by the admin")
    rows = db.get_audit_log(300)
    if not rows:
        st.info("Nothing recorded yet.")
        return
    frame = pd.DataFrame(rows)[["created_at", "admin_username", "action", "target_type", "target_id", "detail"]]
    render_table(frame, max_rows=300)
    export_buttons(frame, "audit_log", "Audit log", "audit_dl")
