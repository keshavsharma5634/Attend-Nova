"""
Teacher's per-subject student report: attendance percentage for every enrolled
student, low-attendance highlighting, warning emails and Excel/PDF export.
"""

import io
from datetime import datetime

import pandas as pd
import streamlit as st

from src.components.table_ui import render_table
from src.utils.export_utils import frame_to_pdf

from src.database.calendar_db import get_subject_roster, get_teacher_logs
from src.utils.attendance_alerts import send_low_attendance_email
from src.utils.attendance_calendar import (
    LOW_ATTENDANCE_PERCENT,
    parse_log_date,
    student_day_map,
    student_summary,
)


def build_report_rows(roster, logs):
    """One row per enrolled student, sorted with the lowest percentage first."""
    by_student = {}
    for log in logs:
        by_student.setdefault(log["student_id"], []).append(log)

    rows = []
    for student in roster:
        attended, sessions, leave, percent = student_summary(by_student.get(student["student_id"], []))
        rows.append({
            "Student": student.get("name") or "-",
            "Email": student.get("email") or "",
            "Attended": attended,
            "Classes": sessions,
            "On leave": leave,
            "Percentage": percent,
        })
    rows.sort(key=lambda r: (r["Percentage"] is None, r["Percentage"] if r["Percentage"] is not None else 0))
    return rows


def build_daywise_frame(roster, logs):
    """Rows = students, columns = dates, cells = P / A / L / -"""
    names = {s["student_id"]: s.get("name") or "-" for s in roster}
    by_student = {}
    for log in logs:
        by_student.setdefault(log["student_id"], []).append(log)
    all_days = sorted({parse_log_date(l["timestamp"]) for l in logs})
    short = {"present": "P", "absent": "A", "on_leave": "L", "pending_verification": "A"}

    data = {}
    for student_id, name in names.items():
        day_map = student_day_map(by_student.get(student_id, []))
        data[name] = [short.get(day_map.get(day), "-") for day in all_days]
    frame = pd.DataFrame(data, index=[d.strftime("%d %b %Y") for d in all_days]).T
    frame.index.name = "Student"
    return frame


def build_excel(subject_name, summary_rows, daywise):
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame(summary_rows).drop(columns=["Email"]).to_excel(writer, sheet_name="Summary", index=False)
        daywise.to_excel(writer, sheet_name="Day-wise")
    return buffer.getvalue()


@st.dialog("Student Attendance Report", width="large")
def teacher_subject_report_dialog(teacher_id, subject):
    subject_id = subject["subject_id"]
    roster = get_subject_roster(subject_id)
    logs = [l for l in get_teacher_logs(teacher_id) if l["subject_id"] == subject_id]

    st.subheader(subject["name"])
    if not roster:
        st.info("No students are enrolled in this subject yet.")
        return

    rows = build_report_rows(roster, logs)
    threshold = st.slider("Low attendance limit (%)", 50, 90, LOW_ATTENDANCE_PERCENT, 5, key=f"limit_{subject_id}")
    low = [r for r in rows if r["Percentage"] is not None and r["Percentage"] < threshold]

    st.markdown(f"**{len(low)}** of {len(rows)} students are below {threshold}%.")

    frame = pd.DataFrame(rows).drop(columns=["Email"])
    render_table(frame, percent_column="Percentage", percent_limit=threshold)

    # ─── Warning emails ───
    st.markdown("#### Send warning email")
    with_email = [r for r in low if r["Email"].strip()]
    without_email = len(low) - len(with_email)
    if not low:
        st.caption("Nobody is below the limit right now.")
    else:
        st.caption(
            f"{len(with_email)} student(s) below the limit have an email address."
            + (f" {without_email} have no email and will be skipped." if without_email else "")
        )
        if with_email and st.button(
            f"Send warning to {len(with_email)} student(s)", key=f"warn_{subject_id}", icon=":material/mail:"
        ):
            sent, failed = 0, []
            with st.spinner("Sending emails..."):
                for r in with_email:
                    ok, error = send_low_attendance_email(
                        r["Email"].strip(), r["Student"], subject["name"], r["Percentage"], threshold
                    )
                    if ok:
                        sent += 1
                    else:
                        failed.append((r["Student"], error))
            if sent:
                st.success(f"Sent {sent} email(s).")
            for name, error in failed:
                st.error(f"{name}: {error}")

    # ─── Export ───
    st.markdown("#### Export")
    daywise = build_daywise_frame(roster, logs)
    stamp = datetime.now().strftime("%Y%m%d")
    safe_name = "".join(c if c.isalnum() else "_" for c in subject["name"])
    left, right = st.columns(2)
    left.download_button(
        "Download Excel", build_excel(subject["name"], rows, daywise),
        file_name=f"{safe_name}_attendance_{stamp}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        icon=":material/download:", width="stretch", key=f"xlsx_{subject_id}",
    )
    right.download_button(
        "Download PDF", frame_to_pdf(frame, f"{subject['name']} - attendance report", f"Minimum required: {threshold}%"),
        file_name=f"{safe_name}_attendance_{stamp}.pdf", mime="application/pdf",
        icon=":material/picture_as_pdf:", width="stretch", key=f"pdf_{subject_id}",
    )
