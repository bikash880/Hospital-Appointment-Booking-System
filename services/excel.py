"""
services/excel.py - Export admin reports to an .xlsx workbook (openpyxl).
One sheet per table, bold blue header row, auto-sized columns, frozen header.
"""
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from services.helpers import format_time

HEADER_FILL = PatternFill("solid", fgColor="0D6EFD")
HEADER_FONT = Font(bold=True, color="FFFFFF")


def _sheet(wb, title, headers, rows, first=False):
    ws = wb.active if first else wb.create_sheet()
    ws.title = title
    ws.append(headers)
    for cell in ws[1]:
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(horizontal="center")
    for r in rows:
        ws.append(list(r))
    for col in ws.columns:   # auto width
        width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 50)
    ws.freeze_panes = "A2"
    return ws


def report_xlsx(start, end, summary, by_department, by_doctor, appointments, payments):
    wb = Workbook()
    _sheet(wb, "Summary", ["Metric", "Value"], [
        ("From", start.isoformat()), ("To", end.isoformat()),
        ("Total appointments", summary["total"]), ("Booked", summary["booked"]),
        ("Completed", summary["completed"]), ("Cancelled", summary["cancelled"]),
        ("Revenue (INR)", float(summary["revenue"] or 0)),
    ], first=True)
    _sheet(wb, "By Department", ["Department", "Total", "Completed", "Cancelled", "Revenue (INR)"],
           [(r["name"], r["total"], int(r["completed"]), int(r["cancelled"]), float(r["revenue"] or 0))
            for r in by_department])
    _sheet(wb, "By Doctor", ["Doctor", "Department", "Total", "Completed", "Avg rating", "Revenue (INR)"],
           [(r["name"], r["department"], r["total"], int(r["completed"]),
             round(float(r["rating"]), 1) if r["rating"] else None, float(r["revenue"] or 0))
            for r in by_doctor])
    _sheet(wb, "Appointments", ["ID", "Date", "Time", "Patient", "Doctor", "Department", "Visit", "Status", "Payment"],
           [(a["id"], a["slot_date"], format_time(a["start_time"]), a["patient_name"], a["doctor_name"],
             a["department"], a["visit_type"], a["status"], a["payment_status"]) for a in appointments])
    _sheet(wb, "Payments", ["ID", "Appointment", "Patient", "Amount (INR)", "Method", "Status", "Paid on"],
           [(p["id"], p["appointment_id"], p["patient_name"], float(p["amount"]), p["method"], p["status"],
             p["created_at"]) for p in payments])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
