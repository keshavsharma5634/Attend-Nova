"""Weekly attendance summary and warning emails for parents, sent through Brevo."""

import html

from src.utils import mailer

TARGET = 75


def _row_html(subject, percent, classes, attended):
    if percent is None:
        shown, color = "No classes yet", "#64748b"
    else:
        shown = f"{percent}%"
        color = "#15803d" if percent >= TARGET else "#b91c1c"
    return (
        f"<tr><td style='padding:6px 10px;border-bottom:1px solid #e2e8f0'>{html.escape(subject)}</td>"
        f"<td style='padding:6px 10px;border-bottom:1px solid #e2e8f0;text-align:center'>{attended} / {classes}</td>"
        f"<td style='padding:6px 10px;border-bottom:1px solid #e2e8f0;text-align:center;color:{color};font-weight:700'>{shown}</td></tr>"
    )


def send_weekly_summary(parent_email, student_name, subject_rows, week_label):
    """
    subject_rows: list of (subject_name, percent_or_None, classes, attended).
    Returns (ok, error_message).
    """
    sender_name = mailer.sender_name()

    low = [r for r in subject_rows if r[1] is not None and r[1] < TARGET]
    note = ""
    if low:
        names = ", ".join(html.escape(r[0]) for r in low)
        note = f"<p style='color:#b91c1c'><b>Attention:</b> attendance is below {TARGET}% in {names}.</p>"

    body = "".join(_row_html(*row) for row in subject_rows) or (
        "<tr><td colspan='3' style='padding:8px'>No subjects are enrolled yet.</td></tr>"
    )
    body_html = (
        f"<p>Dear Parent/Guardian,</p><p>Here is the attendance summary of <b>{html.escape(student_name)}</b> "
        f"up to {html.escape(week_label)}.</p>"
        "<table style='border-collapse:collapse;min-width:320px'>"
        "<tr><th align='left' style='padding:6px 10px'>Subject</th><th style='padding:6px 10px'>Attended</th>"
        f"<th style='padding:6px 10px'>Percentage</th></tr>{body}</table>{note}"
        f"<p>Regards,<br>{html.escape(sender_name)}</p>"
    )
    return mailer.send_html(parent_email, f"Weekly attendance summary: {student_name} ({week_label})", body_html)
