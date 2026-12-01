"""Excel and PDF exports for tables, plus a pair of download buttons."""

import io

import pandas as pd
import streamlit as st
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from src.utils.time_utils import now_ist

TEAL = "0F766E"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def frame_to_excel(frame, sheet_name="Data"):
    """Formatted .xlsx bytes: coloured header, frozen top row, filters and sensible column widths."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name=sheet_name[:31])
        sheet = writer.sheets[sheet_name[:31]]
        header_fill = PatternFill("solid", fgColor=TEAL)
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
            cell.alignment = Alignment(vertical="center")
        for index, column in enumerate(frame.columns, start=1):
            longest = max([len(str(column))] + [len(str(v)) for v in frame[column].head(500)])
            sheet.column_dimensions[get_column_letter(index)].width = min(max(longest + 2, 10), 48)
        sheet.freeze_panes = "A2"
        if len(frame.columns):
            sheet.auto_filter.ref = sheet.dimensions
    return buffer.getvalue()


def frame_to_pdf(frame, title, subtitle=""):
    """A4 PDF with a title, a wrapped table that repeats its header on every page, and page numbers."""
    wide = len(frame.columns) > 5
    page = landscape(A4) if wide else A4
    margin = 12 * mm
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=page, leftMargin=margin, rightMargin=margin, topMargin=margin, bottomMargin=margin + 4 * mm, title=title)

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("t", parent=styles["Title"], alignment=0, fontSize=16, textColor=colors.HexColor("#" + TEAL), spaceAfter=2)
    note_style = ParagraphStyle("n", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#64748b"))
    cell_style = ParagraphStyle("c", parent=styles["Normal"], fontSize=8, leading=10)
    head_style = ParagraphStyle("h", parent=cell_style, textColor=colors.white, fontName="Helvetica-Bold")

    parts = [Paragraph(escape(title), title_style)]
    note = f"Generated {now_ist().strftime('%d %b %Y, %I:%M %p')}  |  {len(frame)} row(s)"
    if subtitle:
        note = f"{subtitle}  |  {note}"
    parts += [Paragraph(escape(note), note_style), Spacer(1, 5 * mm)]

    if frame.empty:
        parts.append(Paragraph("No data.", cell_style))
    else:
        data = [[Paragraph(escape(str(c)), head_style) for c in frame.columns]]
        for row in frame.itertuples(index=False):
            data.append([Paragraph(escape("" if v is None else str(v)), cell_style) for v in row])

        usable = page[0] - 2 * margin
        weights = []
        for column in frame.columns:
            longest = max([len(str(column))] + [len(str(v)) for v in frame[column].head(200)])
            weights.append(min(max(longest, 6), 40))
        total = sum(weights)
        table = Table(data, colWidths=[usable * w / total for w in weights], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#" + TEAL)),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        parts.append(table)

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawRightString(page[0] - margin, 8 * mm, f"Page {document.page}")
        canvas.drawString(margin, 8 * mm, "AttendNova")
        canvas.restoreState()

    doc.build(parts, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def export_buttons(frame, file_stem, title, key, subtitle=""):
    """Two side by side download buttons: Excel and PDF."""
    stamp = now_ist().strftime("%Y%m%d")
    left, right, _ = st.columns([1, 1, 2])
    left.download_button(
        "Excel", frame_to_excel(frame, title[:31] or "Data"), f"{file_stem}_{stamp}.xlsx", XLSX_MIME,
        icon=":material/table_view:", width="stretch", key=f"{key}_xlsx",
    )
    right.download_button(
        "PDF", frame_to_pdf(frame, title, subtitle), f"{file_stem}_{stamp}.pdf", "application/pdf",
        icon=":material/picture_as_pdf:", width="stretch", key=f"{key}_pdf",
    )
