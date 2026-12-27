"""
PDF helpers for the leave workflow.

1. build_leave_application_pdf(...)  -> bytes
   Builds a clean, machine-readable leave application PDF.

2. apply_decision_stamp(...)         -> bytes
   Stamps an existing application PDF with a circular
   "PERMISSION GRANTED" / "PERMISSION REJECTED" seal that contains the
   teacher's digital signature and the decision date.

Requires: reportlab, pypdf  (add both to requirements.txt)
"""

import io
import math

from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

GRANTED_COLOR = colors.HexColor("#15803d")
REJECTED_COLOR = colors.HexColor("#b91c1c")


def _escape(text):
    """Escapes characters that reportlab treats as markup."""
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def build_leave_application_pdf(
    student_name,
    student_id,
    teacher_name,
    subject_name,
    from_date,
    to_date,
    reason_text,
    application_id=None,
    proof_filename=None,
):
    """
    Returns the leave application as PDF bytes.

    reason_text is the (AI-polished) body of the application.
    proof_filename is only mentioned as "attached"; the proof itself is
    stored separately and is never merged into this PDF.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=22 * mm,
        rightMargin=22 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title="Leave Application",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "LeaveTitle", parent=styles["Title"], fontSize=20, spaceAfter=10
    )
    body_style = ParagraphStyle(
        "LeaveBody", parent=styles["BodyText"], fontSize=11.5, leading=17
    )

    same_day = str(from_date) == str(to_date)
    period = str(from_date) if same_day else f"{from_date} to {to_date}"

    details = [
        ["Student", f"{student_name} (ID: {student_id})"],
        ["To", teacher_name],
        ["Subject", subject_name or "-"],
        ["Leave period", period],
    ]
    if application_id is not None:
        details.append(["Application ID", str(application_id)])

    table = Table(
        [[_escape(k), _escape(v)] for k, v in details],
        colWidths=[38 * mm, 120 * mm],
    )
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 11),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )

    story = [
        Paragraph("Leave Application", title_style),
        Spacer(1, 6 * mm),
        table,
        Spacer(1, 8 * mm),
        Paragraph("Dear " + _escape(teacher_name) + ",", body_style),
        Spacer(1, 3 * mm),
    ]

    for paragraph in str(reason_text or "").split("\n"):
        if paragraph.strip():
            story.append(Paragraph(_escape(paragraph.strip()), body_style))
            story.append(Spacer(1, 2 * mm))

    story.append(Spacer(1, 6 * mm))
    if proof_filename:
        story.append(
            Paragraph(
                "Supporting proof attached: " + _escape(proof_filename), body_style
            )
        )
        story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("Thank you,<br/>" + _escape(student_name), body_style))

    doc.build(story)
    return buffer.getvalue()


def _draw_arc_text(c, text, cx, cy, radius, center_angle_deg, font, size, top=True):
    """
    Draws text along a circle.
    top=True  : text reads left to right over the top of the circle.
    top=False : text reads left to right along the bottom of the circle.
    """
    c.setFont(font, size)
    widths = [c.stringWidth(ch, font, size) for ch in text]
    total_angle = sum(widths) / radius
    center = math.radians(center_angle_deg)

    if top:
        angle = center + total_angle / 2
        for ch, w in zip(text, widths):
            mid = angle - (w / 2) / radius
            x = cx + radius * math.cos(mid)
            y = cy + radius * math.sin(mid)
            c.saveState()
            c.translate(x, y)
            c.rotate(math.degrees(mid) - 90)
            c.drawCentredString(0, 0, ch)
            c.restoreState()
            angle -= w / radius
    else:
        angle = center - total_angle / 2
        for ch, w in zip(text, widths):
            mid = angle + (w / 2) / radius
            x = cx + radius * math.cos(mid)
            y = cy + radius * math.sin(mid)
            c.saveState()
            c.translate(x, y)
            c.rotate(math.degrees(mid) + 90)
            c.drawCentredString(0, 0, ch)
            c.restoreState()
            angle += w / radius


def _build_stamp_overlay(
    page_width,
    page_height,
    granted,
    teacher_name,
    decided_on,
    signature_png_bytes,
    stamp_diameter=46 * mm,
    margin=18 * mm,
):
    """Returns a single-page PDF (bytes) that contains only the stamp."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=(page_width, page_height))

    color = GRANTED_COLOR if granted else REJECTED_COLOR
    label = "PERMISSION GRANTED" if granted else "PERMISSION REJECTED"

    radius = stamp_diameter / 2
    cx = page_width - margin - radius
    cy = margin + radius + 12 * mm

    c.saveState()
    c.setStrokeColor(color)
    c.setFillColor(color)

    # Outer and inner rings
    c.setLineWidth(2.2)
    c.circle(cx, cy, radius, stroke=1, fill=0)
    c.setLineWidth(0.9)
    c.circle(cx, cy, radius - 4.5 * mm, stroke=1, fill=0)
    c.circle(cx, cy, radius * 0.60, stroke=1, fill=0)

    # Text along the ring
    text_radius = radius * 0.60 + 3.2 * mm
    _draw_arc_text(
        c, label, cx, cy, text_radius, 90, "Helvetica-Bold", 8.2, top=True
    )
    _draw_arc_text(
        c, str(decided_on), cx, cy, text_radius + 2.2 * mm, 270,
        "Helvetica-Bold", 8.2, top=False,
    )

    # Small separators between the top and bottom text
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(cx - text_radius - 1.4 * mm, cy - 1.5, "*")
    c.drawCentredString(cx + text_radius + 1.4 * mm, cy - 1.5, "*")

    # Teacher signature in the center
    inner = radius * 0.60
    if signature_png_bytes:
        try:
            image = ImageReader(io.BytesIO(signature_png_bytes))
            box = inner * 1.55
            c.drawImage(
                image,
                cx - box / 2,
                cy - box / 2 + 1.5 * mm,
                width=box,
                height=box,
                preserveAspectRatio=True,
                anchor="c",
                mask="auto",
            )
        except Exception:
            signature_png_bytes = None

    if not signature_png_bytes:
        c.setFont("Helvetica-Oblique", 9)
        c.drawCentredString(cx, cy + 1 * mm, "Signed")

    c.setFont("Helvetica", 6.5)
    c.drawCentredString(cx, cy - inner + 3 * mm, str(teacher_name)[:28])

    c.restoreState()
    c.showPage()
    c.save()
    return buffer.getvalue()


def apply_decision_stamp(
    original_pdf_bytes,
    granted,
    teacher_name,
    decided_on,
    signature_png_bytes=None,
):
    """
    Returns a copy of the application PDF with the decision stamp placed
    on the last page (bottom right).

    granted               : True for "PERMISSION GRANTED", False for "PERMISSION REJECTED"
    decided_on            : date string shown on the stamp (e.g. "01 Nov 2026")
    signature_png_bytes   : the teacher's saved signature image (PNG with transparent
                            background works best); optional.
    """
    reader = PdfReader(io.BytesIO(original_pdf_bytes))
    writer = PdfWriter()

    last_index = len(reader.pages) - 1
    for index, source_page in enumerate(reader.pages):
        # Add the page to the writer first. Newer pypdf versions only allow merging
        # into a page that already belongs to a writer.
        page = writer.add_page(source_page)
        if index == last_index:
            width = float(page.mediabox.width)
            height = float(page.mediabox.height)
            overlay_bytes = _build_stamp_overlay(
                width, height, granted, teacher_name, decided_on, signature_png_bytes
            )
            overlay_page = PdfReader(io.BytesIO(overlay_bytes)).pages[0]
            page.merge_page(overlay_page)

    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()
