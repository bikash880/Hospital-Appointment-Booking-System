"""
services/reminders.py - Appointment reminders by email, SMS and in-app.

send_due_reminders() finds booked appointments starting within the next
REMINDER_HOURS_BEFORE hours that have not been reminded yet, notifies the
patient and sets reminder_sent = 1 (so nobody gets two reminders).

It runs:
  * automatically every REMINDER_CHECK_MINUTES in a background thread
    started by app.py (ENABLE_SCHEDULER=true, the default), and
  * on demand:  flask --app app send-reminders   (e.g. from Task Scheduler/cron)
"""
import threading
import time

from db import execute, query_all
from services.helpers import format_date, format_time
from services.notify import notify_all_channels


def send_due_reminders(app):
    with app.app_context():
        hours = app.config["REMINDER_HOURS_BEFORE"]
        due = query_all(
            """SELECT a.id, a.visit_type, a.video_link, a.payment_status, s.slot_date, s.start_time,
                      p.id AS pid, p.name, p.email, p.phone, du.name AS doctor_name
               FROM appointments a
               JOIN time_slots s ON s.id = a.slot_id
               JOIN users p      ON p.id = a.patient_id
               JOIN doctors d    ON d.id = a.doctor_id
               JOIN users du     ON du.id = d.user_id
               WHERE a.status = 'booked' AND a.reminder_sent = 0
                 AND TIMESTAMP(s.slot_date, s.start_time) BETWEEN NOW() AND NOW() + INTERVAL %s HOUR""",
            (hours,),
        )
        for a in due:
            where = ("Online video visit - join from My Appointments" if a["visit_type"] == "video"
                     else "In-clinic visit - please arrive 15 minutes early")
            msg = (f"Reminder: appointment with {a['doctor_name']} on {format_date(a['slot_date'])} "
                   f"at {format_time(a['start_time'])}. {where}.")
            user = {"id": a["pid"], "name": a["name"], "email": a["email"], "phone": a["phone"]}
            notify_all_channels(user, "Appointment reminder", msg, "/patient/appointments")
            execute("UPDATE appointments SET reminder_sent = 1 WHERE id = %s", (a["id"],))
        return len(due)


def start_scheduler(app):
    """Background daemon thread - dies with the server process."""
    interval = app.config["REMINDER_CHECK_MINUTES"] * 60

    def loop():
        while True:
            try:
                n = send_due_reminders(app)
                if n:
                    app.logger.info("Sent %d appointment reminder(s)", n)
            except Exception:
                app.logger.exception("Reminder job failed")
            time.sleep(interval)

    threading.Thread(target=loop, name="reminder-scheduler", daemon=True).start()
