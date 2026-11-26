"""
routes/doctor.py - Doctor module:
    dashboard (today's appointments), time slots, leave days, appointments,
    digital prescriptions, patient history, earnings summary, profile.

Every query is filtered by session["doctor_id"], so a doctor can only see
and change their own slots, appointments and patients.
"""
from datetime import date, datetime, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import execute, get_db, query_all, query_one, query_value
from routes.auth import password_problems
from routes.patient import APPT_SELECT, load_prescription
from services.helpers import format_date, format_time, save_upload
from services.notify import notify, notify_all_channels
from services.security import login_required

doctor_bp = Blueprint("doctor", __name__)


def did():
    return session["doctor_id"]


def my_appointment(appt_id):
    a = query_one(APPT_SELECT + " WHERE a.id=%s AND a.doctor_id=%s", (appt_id, did()))
    if not a:
        abort(404)
    return a


# ================================================================ DASHBOARD
@doctor_bp.route("/dashboard")
@login_required("doctor")
def dashboard():
    today = query_all(APPT_SELECT + """ WHERE a.doctor_id=%s AND s.slot_date=CURDATE() AND a.status<>'cancelled'
                      ORDER BY s.start_time""", (did(),))
    stats = query_one(
        """SELECT
             (SELECT COUNT(*) FROM appointments a JOIN time_slots s ON s.id=a.slot_id
               WHERE a.doctor_id=%s AND a.status='booked' AND TIMESTAMP(s.slot_date,s.start_time) >= NOW()) upcoming,
             (SELECT COUNT(*) FROM time_slots WHERE doctor_id=%s AND is_booked=0
               AND TIMESTAMP(slot_date,start_time) > NOW()) free_slots,
             (SELECT COUNT(DISTINCT patient_id) FROM appointments WHERE doctor_id=%s AND status='completed') patients,
             (SELECT COALESCE(SUM(p.amount),0) FROM payments p JOIN appointments a ON a.id=p.appointment_id
               WHERE a.doctor_id=%s AND p.status='paid'
                 AND DATE_FORMAT(p.created_at,'%%Y-%%m') = DATE_FORMAT(CURDATE(),'%%Y-%%m')) month_earnings,
             (SELECT ROUND(AVG(rating),1) FROM reviews WHERE doctor_id=%s AND is_approved=1) rating""",
        (did(),) * 5)
    reviews = query_all("""SELECT r.*, p.name AS patient_name FROM reviews r JOIN users p ON p.id=r.patient_id
                           WHERE r.doctor_id=%s ORDER BY r.created_at DESC LIMIT 4""", (did(),))
    announcements = query_all("SELECT * FROM announcements WHERE is_active=1 AND audience IN ('all','doctor') "
                              "ORDER BY id DESC LIMIT 3")
    now = datetime.now()
    next_up = next((a for a in today if a["status"] == "booked"
                    and datetime.combine(a["slot_date"], datetime.min.time()) + a["end_time"] > now), None)
    return render_template("doctor/dashboard.html", today=today, stats=stats, reviews=reviews,
                           announcements=announcements, next_up=next_up)


# ================================================================ TIME SLOTS
@doctor_bp.route("/slots", methods=["GET", "POST"])
@login_required("doctor")
def slots():
    """Generate slots for a date range: e.g. 9:00-13:00, 30 min, for 5 days,
    skipping Sundays, leave days, past times and overlaps with existing slots."""
    if request.method == "POST":
        try:
            first = date.fromisoformat(request.form["slot_date"])
            start = datetime.strptime(request.form["start_time"], "%H:%M").time()
            end = datetime.strptime(request.form["end_time"], "%H:%M").time()
            duration = int(request.form["duration"])
            days = max(1, min(int(request.form.get("days", 1)), 30))
        except (KeyError, ValueError):
            flash("Please fill in all fields with valid values.", "danger")
            return redirect(url_for("doctor.slots"))
        skip_sundays = bool(request.form.get("skip_sundays"))

        if first < date.today():
            flash("Start date cannot be in the past.", "danger")
        elif first + timedelta(days=days - 1) > date.today() + timedelta(days=90):
            flash("Slots can be created at most 90 days in advance.", "danger")
        elif start >= end:
            flash("End time must be after start time.", "danger")
        elif duration not in (10, 15, 20, 30, 45, 60):
            flash("Invalid slot duration.", "danger")
        else:
            leaves = {r["leave_date"] for r in query_all(
                "SELECT leave_date FROM doctor_leaves WHERE doctor_id=%s AND leave_date >= %s", (did(), first))}
            created = skipped = 0
            step, now = timedelta(minutes=duration), datetime.now()
            for i in range(days):
                day = first + timedelta(days=i)
                if day in leaves or (skip_sundays and day.weekday() == 6):
                    continue
                cur_t, end_dt = datetime.combine(day, start), datetime.combine(day, end)
                while cur_t + step <= end_dt:
                    s, e = cur_t.strftime("%H:%M:%S"), (cur_t + step).strftime("%H:%M:%S")
                    # overlap: existing.start < new.end AND existing.end > new.start
                    clash = query_one("""SELECT id FROM time_slots WHERE doctor_id=%s AND slot_date=%s
                                         AND start_time < %s AND end_time > %s""", (did(), day, e, s))
                    if cur_t <= now or clash:
                        skipped += 1
                    else:
                        execute("INSERT INTO time_slots (doctor_id, slot_date, start_time, end_time) VALUES (%s,%s,%s,%s)",
                                (did(), day, s, e))
                        created += 1
                    cur_t += step
            if created:
                flash(f"{created} slot(s) created, {skipped} skipped (overlap/past). Leave days and "
                      f"{'Sundays ' if skip_sundays else ''}were excluded.", "success")
            else:
                flash("No slots created - they overlap existing slots, fall on leave days or are in the past.", "warning")
        return redirect(url_for("doctor.slots"))

    on = request.args.get("date", "")
    sql = """SELECT s.*, p.name AS patient_name, a.visit_type FROM time_slots s
             LEFT JOIN appointments a ON a.slot_id=s.id AND a.status IN ('booked','completed')
             LEFT JOIN users p ON p.id=a.patient_id
             WHERE s.doctor_id=%s AND s.slot_date >= CURDATE()"""
    params = [did()]
    if on:
        sql += " AND s.slot_date=%s"
        params.append(on)
    rows = query_all(sql + " ORDER BY s.slot_date, s.start_time LIMIT 400", tuple(params))
    return render_template("doctor/slots.html", slots=rows, today=date.today().isoformat(), on=on)


@doctor_bp.route("/slots/<int:slot_id>/delete", methods=["POST"])
@login_required("doctor")
def delete_slot(slot_id):
    slot = query_one("SELECT * FROM time_slots WHERE id=%s AND doctor_id=%s", (slot_id, did()))
    if not slot:
        flash("Slot not found.", "warning")
    elif slot["is_booked"]:
        flash("A booked slot cannot be deleted. Ask the patient to reschedule instead.", "danger")
    elif query_one("SELECT id FROM appointments WHERE slot_id=%s", (slot_id,)):
        flash("This slot has appointment history and is kept for records.", "warning")
    else:
        execute("DELETE FROM time_slots WHERE id=%s AND is_booked=0", (slot_id,))
        flash("Slot deleted.", "info")
    return redirect(request.referrer or url_for("doctor.slots"))


# ================================================================ LEAVE DAYS
@doctor_bp.route("/leaves", methods=["GET", "POST"])
@login_required("doctor")
def leaves():
    if request.method == "POST":
        try:
            day = date.fromisoformat(request.form.get("leave_date", ""))
        except ValueError:
            flash("Choose a valid date.", "danger")
            return redirect(url_for("doctor.leaves"))
        reason = request.form.get("reason", "").strip()[:150]
        booked = query_value("""SELECT COUNT(*) FROM appointments a JOIN time_slots s ON s.id=a.slot_id
                                WHERE a.doctor_id=%s AND s.slot_date=%s AND a.status='booked'""", (did(), day))
        if day < date.today():
            flash("Leave date cannot be in the past.", "danger")
        elif booked:
            flash(f"You have {booked} booked appointment(s) on {format_date(day)}. Complete them or ask the "
                  "patients to reschedule before marking leave.", "danger")
        elif query_one("SELECT id FROM doctor_leaves WHERE doctor_id=%s AND leave_date=%s", (did(), day)):
            flash("That day is already marked as leave.", "warning")
        else:
            execute("INSERT INTO doctor_leaves (doctor_id, leave_date, reason) VALUES (%s,%s,%s)", (did(), day, reason))
            # remove free slots without history on that day
            _, removed = execute("""DELETE s FROM time_slots s LEFT JOIN appointments a ON a.slot_id=s.id
                                    WHERE s.doctor_id=%s AND s.slot_date=%s AND s.is_booked=0 AND a.id IS NULL""",
                                 (did(), day))
            flash(f"Leave added for {format_date(day)}. {removed} free slot(s) removed.", "success")
        return redirect(url_for("doctor.leaves"))
    rows = query_all("SELECT * FROM doctor_leaves WHERE doctor_id=%s ORDER BY leave_date DESC", (did(),))
    return render_template("doctor/leaves.html", leaves=rows, today=date.today().isoformat())


@doctor_bp.route("/leaves/<int:leave_id>/delete", methods=["POST"])
@login_required("doctor")
def delete_leave(leave_id):
    execute("DELETE FROM doctor_leaves WHERE id=%s AND doctor_id=%s", (leave_id, did()))
    flash("Leave removed. You can now create slots for that day again.", "info")
    return redirect(url_for("doctor.leaves"))


# ================================================================ APPOINTMENTS
@doctor_bp.route("/appointments")
@login_required("doctor")
def appointments():
    f = {k: request.args.get(k, "").strip() for k in ("status", "date", "visit", "q")}
    sql, params = APPT_SELECT + " WHERE a.doctor_id=%s", [did()]
    if f["status"] in ("booked", "completed", "cancelled"):
        sql += " AND a.status=%s"
        params.append(f["status"])
    if f["date"]:
        sql += " AND s.slot_date=%s"
        params.append(f["date"])
    if f["visit"] in ("clinic", "video"):
        sql += " AND a.visit_type=%s"
        params.append(f["visit"])
    if f["q"]:
        sql += " AND p.name LIKE %s"
        params.append(f"%{f['q']}%")
    rows = query_all(sql + " ORDER BY s.slot_date DESC, s.start_time LIMIT 300", tuple(params))
    return render_template("doctor/appointments.html", appointments=rows, f=f)


@doctor_bp.route("/appointments/<int:appt_id>/complete", methods=["POST"])
@login_required("doctor")
def complete(appt_id):
    _, n = execute("UPDATE appointments SET status='completed' WHERE id=%s AND doctor_id=%s AND status='booked'",
                   (appt_id, did()))
    flash("Marked as completed." if n else "Could not update this appointment.", "success" if n else "warning")
    return redirect(request.referrer or url_for("doctor.appointments"))


@doctor_bp.route("/appointments/<int:appt_id>/prescription", methods=["GET", "POST"])
@login_required("doctor")
def prescription(appt_id):
    """Write or edit a digital prescription. Saving also completes the visit."""
    a = my_appointment(appt_id)
    if a["status"] == "cancelled":
        flash("Cannot prescribe for a cancelled appointment.", "warning")
        return redirect(url_for("doctor.appointments"))
    rx, items = load_prescription(appt_id)

    if request.method == "POST":
        diagnosis = request.form.get("diagnosis", "").strip()
        advice = request.form.get("advice", "").strip()
        follow_up = request.form.get("follow_up_date") or None
        rows = list(zip(*(request.form.getlist(k + "[]") for k in
                          ("medicine", "dosage", "frequency", "duration", "instructions"))))
        meds = [tuple(x.strip()[:150] for x in r) for r in rows if r[0].strip()]
        if len(diagnosis) < 3 or not meds:
            flash("Enter a diagnosis and at least one medicine.", "danger")
            return render_template("doctor/prescription_form.html", a=a, rx=rx, items=items,
                                   form=request.form, meds=rows)
        db = get_db()
        cur = db.cursor()
        try:
            db.start_transaction()
            if rx:
                cur.execute("UPDATE prescriptions SET diagnosis=%s, advice=%s, follow_up_date=%s WHERE id=%s",
                            (diagnosis[:255], advice, follow_up, rx["id"]))
                rx_id = rx["id"]
                cur.execute("DELETE FROM prescription_items WHERE prescription_id=%s", (rx_id,))
            else:
                cur.execute("INSERT INTO prescriptions (appointment_id, diagnosis, advice, follow_up_date) "
                            "VALUES (%s,%s,%s,%s)", (appt_id, diagnosis[:255], advice, follow_up))
                rx_id = cur.lastrowid
            cur.executemany("""INSERT INTO prescription_items (prescription_id, medicine, dosage, frequency, duration,
                               instructions) VALUES (%s,%s,%s,%s,%s,%s)""", [(rx_id, *m) for m in meds])
            cur.execute("UPDATE appointments SET status='completed' WHERE id=%s AND status='booked'", (appt_id,))
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            cur.close()
        patient = query_one("SELECT * FROM users WHERE id=%s", (a["patient_id"],))
        notify_all_channels(patient, "Prescription ready",
                            f"{a['doctor_name']} has {'updated' if rx else 'added'} your prescription for the visit on "
                            f"{format_date(a['slot_date'])}. View or download it from My Appointments.",
                            f"/patient/prescription/{appt_id}", sms=False)
        flash("Prescription saved and appointment marked completed.", "success")
        return redirect(url_for("patient.prescription", appt_id=appt_id))

    meds = [(i["medicine"], i["dosage"], i["frequency"], i["duration"], i["instructions"]) for i in items] or [("",) * 5]
    form = rx or {}
    return render_template("doctor/prescription_form.html", a=a, rx=rx, form=form, meds=meds)


# ================================================================ PATIENT HISTORY
@doctor_bp.route("/patients")
@login_required("doctor")
def patients():
    q = request.args.get("q", "").strip()
    rows = query_all(
        """SELECT p.id, p.name, p.phone, p.gender, p.dob, p.blood_group, COUNT(a.id) visits,
                  MAX(s.slot_date) last_visit
           FROM appointments a JOIN users p ON p.id=a.patient_id JOIN time_slots s ON s.id=a.slot_id
           WHERE a.doctor_id=%s AND a.status<>'cancelled' AND p.name LIKE %s
           GROUP BY p.id, p.name, p.phone, p.gender, p.dob, p.blood_group ORDER BY last_visit DESC""",
        (did(), f"%{q}%"))
    return render_template("doctor/patients.html", patients=rows, q=q, today=date.today())


@doctor_bp.route("/patients/<int:patient_id>")
@login_required("doctor")
def patient_history(patient_id):
    """Allowed only if this patient has (had) an appointment with this doctor."""
    if not query_value("SELECT COUNT(*) FROM appointments WHERE doctor_id=%s AND patient_id=%s", (did(), patient_id)):
        abort(404)
    patient = query_one("SELECT * FROM users WHERE id=%s AND role='patient'", (patient_id,))
    history = query_all("SELECT * FROM medical_history WHERE patient_id=%s ORDER BY entry_type, since_date DESC",
                        (patient_id,))
    visits = query_all(APPT_SELECT + """ WHERE a.patient_id=%s AND a.status <> 'cancelled'
                       ORDER BY s.slot_date DESC LIMIT 50""", (patient_id,))
    diagnoses = {r["appointment_id"]: r["diagnosis"] for r in query_all(
        """SELECT rx.appointment_id, rx.diagnosis FROM prescriptions rx JOIN appointments a ON a.id=rx.appointment_id
           WHERE a.patient_id=%s""", (patient_id,))}
    return render_template("doctor/patient_history.html", patient=patient, history=history, visits=visits,
                           diagnoses=diagnoses, today=date.today())


# ================================================================ EARNINGS
@doctor_bp.route("/earnings")
@login_required("doctor")
def earnings():
    summary = query_one(
        """SELECT
             COALESCE(SUM(CASE WHEN p.status='paid' THEN p.amount END),0) total,
             COALESCE(SUM(CASE WHEN p.status='paid' AND DATE_FORMAT(p.created_at,'%%Y-%%m')=DATE_FORMAT(CURDATE(),'%%Y-%%m')
                          THEN p.amount END),0) this_month,
             COALESCE(SUM(CASE WHEN p.status='paid' AND DATE_FORMAT(p.created_at,'%%Y-%%m')=
                          DATE_FORMAT(CURDATE() - INTERVAL 1 MONTH,'%%Y-%%m') THEN p.amount END),0) last_month,
             COALESCE(SUM(CASE WHEN p.status='refunded' THEN p.amount END),0) refunded
           FROM payments p JOIN appointments a ON a.id=p.appointment_id WHERE a.doctor_id=%s""", (did(),))
    pending = query_value("""SELECT SUM(d.consultation_fee) FROM appointments a JOIN doctors d ON d.id=a.doctor_id
                             WHERE a.doctor_id=%s AND a.status IN ('booked','completed') AND a.payment_status='unpaid'""",
                          (did(),))
    monthly = query_all(
        """SELECT DATE_FORMAT(p.created_at,'%%Y-%%m') ym, DATE_FORMAT(MIN(p.created_at),'%%b %%Y') label,
                  COUNT(*) payments, SUM(p.amount) amount,
                  SUM(a.visit_type='video') video, SUM(a.visit_type='clinic') clinic
           FROM payments p JOIN appointments a ON a.id=p.appointment_id
           WHERE a.doctor_id=%s AND p.status='paid' AND p.created_at >= CURDATE() - INTERVAL 6 MONTH
           GROUP BY ym ORDER BY ym""", (did(),))
    by_method = query_all("""SELECT p.method, COUNT(*) n, SUM(p.amount) amount FROM payments p
                             JOIN appointments a ON a.id=p.appointment_id
                             WHERE a.doctor_id=%s AND p.status='paid' GROUP BY p.method ORDER BY amount DESC""", (did(),))
    recent = query_all("""SELECT p.*, u.name AS patient_name, s.slot_date FROM payments p
                          JOIN appointments a ON a.id=p.appointment_id JOIN users u ON u.id=a.patient_id
                          JOIN time_slots s ON s.id=a.slot_id
                          WHERE a.doctor_id=%s ORDER BY p.created_at DESC LIMIT 15""", (did(),))
    return render_template("doctor/earnings.html", summary=summary, pending=pending, monthly=monthly,
                           by_method=by_method, recent=recent)


# ================================================================ PROFILE
@doctor_bp.route("/profile", methods=["GET", "POST"])
@login_required("doctor")
def profile():
    doc = query_one("""SELECT d.*, u.name, u.email, u.phone, u.photo, u.password_hash FROM doctors d
                       JOIN users u ON u.id=d.user_id WHERE d.id=%s""", (did(),))
    if request.method == "POST":
        if request.form.get("action") == "password":
            new = request.form.get("new_password", "")
            if not check_password_hash(doc["password_hash"], request.form.get("current_password", "")):
                flash("Current password is incorrect.", "danger")
            elif problem := password_problems(new):
                flash(problem, "danger")
            elif new != request.form.get("confirm", ""):
                flash("New passwords do not match.", "danger")
            else:
                execute("UPDATE users SET password_hash=%s WHERE id=%s", (generate_password_hash(new), doc["user_id"]))
                flash("Password changed.", "success")
            return redirect(url_for("doctor.profile"))

        phone = request.form.get("phone", "").strip()
        if not (phone.isdigit() and len(phone) == 10):
            flash("Phone must be 10 digits.", "danger")
            return redirect(url_for("doctor.profile"))
        photo = doc["photo"]
        if request.files.get("photo") and request.files["photo"].filename:
            photo = save_upload(request.files["photo"], f"doctor{doc['id']}") or photo
        execute("UPDATE users SET phone=%s, photo=%s WHERE id=%s", (phone, photo, doc["user_id"]))
        execute("UPDATE doctors SET bio=%s, languages=%s, video_consult=%s WHERE id=%s",
                (request.form.get("bio", "").strip()[:2000], request.form.get("languages", "").strip()[:120],
                 1 if request.form.get("video_consult") else 0, did()))
        flash("Profile updated.", "success")
        return redirect(url_for("doctor.profile"))
    return render_template("doctor/profile.html", doc=doc)
