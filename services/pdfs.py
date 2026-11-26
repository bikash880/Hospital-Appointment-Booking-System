"""
services/pdfs.py - PDF documents generated with ReportLab:
    appointment_slip()   - given to the patient after booking
    prescription_pdf()   - digital prescription written by the doctor
    report_pdf()         - admin report for a date range
Each function returns the PDF as bytes, which the route sends as a download.
"""
from io import BytesIO

from flask import current_app
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from services.helpers import format_date, format_time

BRAND = colors.HexColor("#0d6efd")
LIGHT = colors.HexColor("#eef4ff")
STYLES = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=STYLES["Title"], textColor=BRAND, fontSize=18, spaceAfter=4)
H2 = ParagraphStyle("h2", parent=STYLES["Heading2"], textColor=BRAND, fontSize=12, spaceBefore=8)
BODY = ParagraphStyle("body", parent=STYLES["BodyText"], fontSize=10, leading=14)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, textColor=colors.grey)


def _rs(value):
    """ReportLab's built-in fonts have no ₹ glyph, so write 'Rs.'."""
    return "Rs. {:,.0f}".format(float(value or 0))


def _header(title):
    c = current_app.config
    return [
        Paragraph(c["HOSPITAL_NAME"], H1),
        Paragraph(f"{c['HOSPITAL_ADDRESS']}<br/>Phone: {c['HOSPITAL_PHONE']} &nbsp;|&nbsp; "
                  f"Emergency: {c['EMERGENCY_PHONE']}", SMALL),
        Spacer(1, 4 * mm),
        Table([[title]], colWidths=[180 * mm], style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), BRAND), ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 12),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6)])),
        Spacer(1, 5 * mm),
    ]


def _kv_table(rows):
    """Two-column label/value table."""
    t = Table([[Paragraph(f"<b>{k}</b>", BODY), Paragraph(str(v), BODY)] for k, v in rows],
              colWidths=[50 * mm, 130 * mm])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d0d7e2")),
        ("BACKGROUND", (0, 0), (0, -1), LIGHT), ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def _grid(data, widths):
    """Data table with a blue header row and zebra stripes."""
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), BRAND), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d0d7e2")),
    ]
    for i in range(2, len(data), 2):
        style.append(("BACKGROUND", (0, i), (-1, i), LIGHT))
    t.setStyle(TableStyle(style))
    return t


def _build(story):
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm,
                            title="MediBook document", author=current_app.config["HOSPITAL_NAME"])
    doc.build(story)
    return buf.getvalue()


def appointment_slip(a):
    """`a` = appointment row joined with slot, doctor, department and patient."""
    story = _header("APPOINTMENT SLIP")
    rows = [
        ("Appointment No.", f"MB-{a['id']:06d}"),
        ("Patient", f"{a['patient_name']} ({a['patient_phone'] or '-'})"),
        ("Doctor", f"{a['doctor_name']} - {a['specialization']}"),
        ("Department", a["department"]),
        ("Date", format_date(a["slot_date"], "%A, %d %B %Y")),
        ("Time", f"{format_time(a['start_time'])} - {format_time(a['end_time'])}"),
        ("Visit type", "Online video consultation" if a["visit_type"] == "video" else "In-clinic visit"),
        ("Consultation fee", _rs(a["consultation_fee"])),
        ("Payment", a["payment_status"].upper()),
        ("Status", a["status"].upper()),
    ]
    if a["visit_type"] == "video" and a["payment_status"] == "paid" and a.get("video_link"):
        rows.append(("Video link", a["video_link"]))
    if a.get("reason"):
        rows.append(("Reason", a["reason"]))
    story += [_kv_table(rows), Spacer(1, 6 * mm), Paragraph("Instructions", H2)]
    tips = ("Join the video call 5 minutes early from a quiet place with good internet."
            if a["visit_type"] == "video" else
            "Please arrive 15 minutes early and bring this slip, a photo ID and previous reports.")
    story += [Paragraph(f"&bull; {tips}<br/>&bull; To cancel or reschedule, log in to your "
                        "account before the appointment time.", BODY),
              Spacer(1, 10 * mm), Paragraph("This is a computer-generated slip and needs no signature.", SMALL)]
    return _build(story)


def prescription_pdf(rx, items):
    """`rx` = prescription joined with appointment, doctor and patient."""
    story = _header("PRESCRIPTION")
    story.append(_kv_table([
        ("Doctor", f"{rx['doctor_name']}, {rx['qualification'] or ''}<br/>{rx['specialization']}"),
        ("Patient", f"{rx['patient_name']}"
                    + (f", {rx['gender'].title()}" if rx.get("gender") else "")
                    + (f", Blood group {rx['blood_group']}" if rx.get("blood_group") else "")),
        ("Visit date", format_date(rx["slot_date"])),
        ("Diagnosis", rx["diagnosis"]),
    ]))
    story += [Spacer(1, 4 * mm), Paragraph("Rx - Medicines", H2)]
    data = [["#", "Medicine", "Dosage", "Frequency", "Duration", "Instructions"]]
    for i, it in enumerate(items, 1):
        data.append([i, it["medicine"], it["dosage"] or "", it["frequency"] or "",
                     it["duration"] or "", it["instructions"] or ""])
    story.append(_grid(data, [8 * mm, 45 * mm, 25 * mm, 25 * mm, 25 * mm, 52 * mm]))
    if rx.get("advice"):
        story += [Paragraph("Advice", H2), Paragraph(rx["advice"].replace("\n", "<br/>"), BODY)]
    if rx.get("follow_up_date"):
        story += [Paragraph("Follow-up", H2), Paragraph(format_date(rx["follow_up_date"], "%A, %d %B %Y"), BODY)]
    story += [Spacer(1, 15 * mm),
              Paragraph(f"<b>{rx['doctor_name']}</b><br/>Digitally signed via MediBook", BODY),
              Spacer(1, 4 * mm),
              Paragraph("Frequency format: morning-afternoon-night (e.g. 1-0-1). "
                        "Do not change the dose without consulting your doctor.", SMALL)]
    return _build(story)


def report_pdf(start, end, summary, by_department, by_doctor):
    """Admin report for a date range."""
    story = _header(f"HOSPITAL REPORT: {format_date(start)} to {format_date(end)}")
    story += [Paragraph("Summary", H2), _kv_table([
        ("Total appointments", summary["total"]), ("Booked (upcoming)", summary["booked"]),
        ("Completed", summary["completed"]), ("Cancelled", summary["cancelled"]),
        ("Revenue collected", _rs(summary["revenue"])),
    ])]
    story += [Paragraph("By department", H2)]
    data = [["Department", "Total", "Completed", "Cancelled", "Revenue"]]
    data += [[r["name"], r["total"], r["completed"], r["cancelled"], _rs(r["revenue"])] for r in by_department]
    story.append(_grid(data, [60 * mm, 25 * mm, 30 * mm, 30 * mm, 35 * mm]))
    story += [Paragraph("By doctor", H2)]
    data = [["Doctor", "Department", "Total", "Completed", "Rating", "Revenue"]]
    data += [[r["name"], r["department"], r["total"], r["completed"],
              f"{float(r['rating']):.1f}" if r["rating"] else "-", _rs(r["revenue"])] for r in by_doctor]
    story.append(_grid(data, [45 * mm, 40 * mm, 20 * mm, 25 * mm, 20 * mm, 30 * mm]))
    return _build(story)
