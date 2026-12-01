"""Printable student ID card (credit-card size) as PDF bytes."""

import io

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor, white
from reportlab.pdfgen import canvas

from src.utils.batch import row_label

CARD_W, CARD_H = 242.6, 153.0  # 85.6 mm x 54 mm in points
TEAL = HexColor("#0f8f87")
INK = HexColor("#0f172a")


def build_id_card_pdf(student, college_name="AttendNova"):
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(CARD_W, CARD_H))

    pdf.setFillColor(TEAL)
    pdf.rect(0, CARD_H - 30, CARD_W, 30, stroke=0, fill=1)
    pdf.setFillColor(white)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(10, CARD_H - 20, college_name.upper())
    pdf.setFont("Helvetica", 7)
    pdf.drawRightString(CARD_W - 10, CARD_H - 19, "STUDENT ID CARD")

    pdf.setFillColor(INK)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(10, CARD_H - 50, (student.get("name") or "").upper()[:28])
    pdf.setFont("Helvetica", 7.5)
    lines = [
        ("Enrollment", student.get("enrollment_no") or "-"),
        ("Batch", row_label(student) or "-"),
        ("Section", student.get("section") or "-"),
        ("Mobile", student.get("phone") or "-"),
    ]
    y = CARD_H - 66
    for label, value in lines:
        pdf.setFont("Helvetica-Bold", 7.5)
        pdf.drawString(10, y, f"{label}:")
        pdf.setFont("Helvetica", 7.5)
        text = str(value)
        pdf.drawString(55, y, text if len(text) <= 38 else text[:36] + "..")
        y -= 12

    qr = QrCodeWidget(str(student.get("enrollment_no") or student.get("student_id") or ""))
    x0, y0, x1, y1 = qr.getBounds()
    size = 48
    drawing = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
    drawing.add(qr)
    renderPDF.draw(drawing, pdf, CARD_W - size - 10, 12)

    pdf.setFillColor(TEAL)
    pdf.rect(0, 0, CARD_W, 6, stroke=0, fill=1)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
