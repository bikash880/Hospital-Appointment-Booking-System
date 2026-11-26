"""
routes/patient.py - Patient module:
    dashboard, profile (+photo, password), medical history,
    book (in-clinic / video) -> pay, my appointments, cancel (auto refund),
    reschedule, PDF appointment slip, prescription view/PDF, rate & review.

DOUBLE-BOOKING PREVENTION (book and reschedule):
  1. Only free future slots are offered.
  2. A transaction locks the slot row with SELECT ... FOR UPDATE and flips it
     with UPDATE ... WHERE is_booked = 0 (rowcount must be 1). A second patient
     clicking at the same moment waits for the lock, then sees the slot taken.
  3. UNIQUE(appointments.active_slot_id) in MySQL rejects any duplicate active
     booking even if application code were wrong.
"""
from datetime import date, datetime

import mysql.connector
from flask import (Blueprint, Response, abort, flash, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from db import execute, get_db, query_all, query_one, query_value
from routes.auth import password_problems
from services import payments as gateway
from services.doctors import free_slots, get_doctor
from services.helpers import format_date, format_time, save_upload, slot_start, video_room_link
from services.notify import notify, notify_all_channels
from services.pdfs import appointment_slip, prescription_pdf
from services.security import login_required

patient_bp = Blueprint("patient", __name__)

# Appointment + slot + doctor + department + patient in one row
APPT_SELECT = """
    SELECT a.*, s.slot_date, s.start_time, s.end_time,
           d.id AS doctor_id, d.specialization, d.consultation_fee, d.qualification,
           du.name AS doctor_name, du.photo, du.gender AS doctor_gender, dep.name AS department,
           p.name AS patient_name, p.email AS patient_email, p.phone AS patient_phone,
           TIMESTAMP(s.slot_date, s.start_time) > NOW() AS is_future,
           (SELECT id FROM prescriptions WHERE appointment_id = a.id) AS prescription_id,
           (SELECT rating FROM reviews WHERE appointment_id = a.id)   AS my_rating
    FROM appointments a
    JOIN time_slots s    ON s.id = a.slot_id
    JOIN doctors d       ON d.id = a.doctor_id
    JOIN users du        ON du.id = d.user_id
    JOIN departments dep ON dep.id = d.department_id
    JOIN users p         ON p.id = a.patient_id
"""


def me():
    return query_one("SELECT * FROM users WHERE id=%s", (session["user_id"],))


def own_appointment(appt_id):
    """The appointment if it belongs to the logged-in patient, else 404."""
    a = query_one(APPT_SELECT + " WHERE a.id=%s AND a.patient_id=%s", (appt_id, session["user_id"]))
    if not a:
        abort(404)
    return a


def doctor_user(doctor_id):
    return query_one("SELECT u.* FROM doctors d JOIN users u ON u.id=d.user_id WHERE d.id=%s", (doctor_id,))


# ================================================================ DASHBOARD
@patient_bp.route("/dashboard")
@login_required("patient")
def dashboard():
    pid = session["user_id"]
    upcoming = query_all(APPT_SELECT + """ WHERE a.patient_id=%s AND a.status='booked'
                         AND TIMESTAMP(s.slot_date, s.start_time) >= NOW() - INTERVAL 30 MINUTE
                         ORDER BY s.slot_date, s.start_time""", (pid,))
    stats = query_one(
        """SELECT COUNT(*) total, COALESCE(SUM(status='booked'),0) booked,
                  COALESCE(SUM(status='completed'),0) completed, COALESCE(SUM(status='cancelled'),0) cancelled
           FROM appointments WHERE patient_id=%s""", (pid,))
    spent = query_value("""SELECT SUM(p.amount) FROM payments p JOIN appointments a ON a.id=p.appointment_id
                           WHERE a.patient_id=%s AND p.status='paid'""", (pid,))
    prescriptions = query_all(APPT_SELECT + """ WHERE a.patient_id=%s AND a.status='completed'
                              AND EXISTS (SELECT 1 FROM prescriptions x WHERE x.appointment_id=a.id)
                              ORDER BY s.slot_date DESC LIMIT 4""", (pid,))
    announcements = query_all("SELECT * FROM announcements WHERE is_active=1 AND audience IN ('all','patient') "
                              "ORDER BY id DESC LIMIT 3")
    to_review = query_value("""SELECT COUNT(*) FROM appointments a WHERE a.patient_id=%s AND a.status='completed'
                               AND NOT EXISTS (SELECT 1 FROM reviews r WHERE r.appointment_id=a.id)""", (pid,))
    return render_template("patient/dashboard.html", upcoming=upcoming, stats=stats, spent=spent,
                           prescriptions=prescriptions, announcements=announcements, to_review=to_review,
                           user=me())


# ================================================================ PROFILE + HISTORY
@patient_bp.route("/profile", methods=["GET", "POST"])
@login_required("patient")
def profile():
    user = me()
    if request.method == "POST":
        f = {k: request.form.get(k, "").strip() for k in
             ("name", "phone", "gender", "dob", "blood_group", "address", "emergency_contact")}
        if len(f["name"]) < 3 or not (f["phone"].isdigit() and len(f["phone"]) == 10):
            flash("Please enter a valid name and 10-digit phone number.", "danger")
            return redirect(url_for("patient.profile"))
        if f["dob"]:
            try:
                if date.fromisoformat(f["dob"]) >= date.today():
                    raise ValueError
            except ValueError:
                flash("Enter a valid date of birth.", "danger")
                return redirect(url_for("patient.profile"))
        photo = user["photo"]
        if request.files.get("photo") and request.files["photo"].filename:
            photo = save_upload(request.files["photo"], f"patient{user['id']}")
            if not photo:
                flash("Photo must be a PNG, JPG or WEBP image.", "danger")
                return redirect(url_for("patient.profile"))
        execute("""UPDATE users SET name=%s, phone=%s, gender=%s, dob=%s, blood_group=%s, address=%s,
                   emergency_contact=%s, photo=%s WHERE id=%s""",
                (f["name"], f["phone"], f["gender"] or None, f["dob"] or None, f["blood_group"] or None,
                 f["address"] or None, f["emergency_contact"] or None, photo, user["id"]))
        session["name"] = f["name"]
        flash("Profile updated.", "success")
        return redirect(url_for("patient.profile"))

    history = query_all("SELECT * FROM medical_history WHERE patient_id=%s ORDER BY entry_type, since_date DESC",
                        (user["id"],))
    visits = query_all(APPT_SELECT + """ WHERE a.patient_id=%s AND a.status='completed'
                       ORDER BY s.slot_date DESC LIMIT 20""", (user["id"],))
    return render_template("patient/profile.html", user=user, history=history, visits=visits,
                           today=date.today().isoformat())


@patient_bp.route("/profile/password", methods=["POST"])
@login_required("patient")
def change_password():
    user = me()
    new = request.form.get("new_password", "")
    if not check_password_hash(user["password_hash"], request.form.get("current_password", "")):
        flash("Current password is incorrect.", "danger")
    elif problem := password_problems(new):
        flash(problem, "danger")
    elif new != request.form.get("confirm", ""):
        flash("New passwords do not match.", "danger")
    else:
        execute("UPDATE users SET password_hash=%s WHERE id=%s", (generate_password_hash(new), user["id"]))
        flash("Password changed successfully.", "success")
    return redirect(url_for("patient.profile") + "#security")


@patient_bp.route("/history", methods=["POST"])
@login_required("patient")
def add_history():
    entry_type = request.form.get("entry_type")
    title = request.form.get("title", "").strip()
    if entry_type not in ("condition", "allergy", "surgery", "medication") or len(title) < 2:
        flash("Choose a type and enter a title.", "danger")
    else:
        execute("INSERT INTO medical_history (patient_id, entry_type, title, since_date, notes) VALUES (%s,%s,%s,%s,%s)",
                (session["user_id"], entry_type, title[:120], request.form.get("since_date") or None,
                 request.form.get("notes", "").strip()[:255] or None))
        flash("Medical history updated.", "success")
    return redirect(url_for("patient.profile") + "#history")


@patient_bp.route("/history/<int:entry_id>/delete", methods=["POST"])
@login_required("patient")
def delete_history(entry_id):
    execute("DELETE FROM medical_history WHERE id=%s AND patient_id=%s", (entry_id, session["user_id"]))
    flash("Entry removed.", "info")
    return redirect(url_for("patient.profile") + "#history")


# ================================================================ BOOKING
@patient_bp.route("/book/<int:slot_id>", methods=["GET", "POST"])
@login_required("patient")
def book(slot_id):
    slot = query_one("SELECT * FROM time_slots WHERE id=%s", (slot_id,))
    doctor = get_doctor(slot["doctor_id"]) if slot else None
    if not slot or not doctor:
        flash("That slot is not available.", "warning")
        return redirect(url_for("main.doctors"))
    back = url_for("main.doctor_profile", doctor_id=doctor["id"])

    if request.method == "GET":
        if slot["is_booked"] or slot_start(slot["slot_date"], slot["start_time"]) <= datetime.now():
            flash("Sorry, this slot has just been booked or has passed. Please choose another.", "warning")
            return redirect(back)
        return render_template("patient/book.html", slot=slot, doctor=doctor,
                               online_enabled=True, razorpay=gateway.razorpay_enabled())

    # ------------------------------ POST: validate choices
    visit_type = request.form.get("visit_type", "clinic")
    pay_mode = request.form.get("pay_mode", "online")
    reason = request.form.get("reason", "").strip()[:255]
    if visit_type not in ("clinic", "video") or (visit_type == "video" and not doctor["video_consult"]):
        flash("This doctor does not offer that visit type.", "danger")
        return redirect(request.url)
    if visit_type == "video":
        pay_mode = "online"          # video visits must be prepaid

    pid = session["user_id"]
    db = get_db()
    cur = db.cursor(dictionary=True)
    try:
        db.start_transaction()
        # Layer 2: lock the slot row until COMMIT/ROLLBACK
        cur.execute("SELECT * FROM time_slots WHERE id=%s FOR UPDATE", (slot_id,))
        locked = cur.fetchone()
        if not locked or locked["is_booked"]:
            # Double-click on "Confirm": the slot is taken by THIS patient - say so, don't blame "someone else"
            cur.execute("SELECT id FROM appointments WHERE slot_id=%s AND patient_id=%s AND status='booked'",
                        (slot_id, pid))
            mine = cur.fetchone()
            db.rollback()
            if mine:
                flash("You have already booked this slot.", "info")
                return redirect(url_for("patient.appointments"))
            flash("Sorry, this slot was just booked by someone else. Please pick another.", "danger")
            return redirect(back)
        if slot_start(locked["slot_date"], locked["start_time"]) <= datetime.now():
            db.rollback()
            flash("You cannot book a slot in the past.", "danger")
            return redirect(back)
        # A patient cannot be in two appointments at the same time
        cur.execute("""SELECT a.id FROM appointments a JOIN time_slots s ON s.id=a.slot_id
                       WHERE a.patient_id=%s AND a.status='booked' AND s.slot_date=%s
                         AND s.start_time < %s AND s.end_time > %s""",
                    (pid, locked["slot_date"], locked["end_time"], locked["start_time"]))
        if cur.fetchone():
            db.rollback()
            flash("You already have another appointment at this time.", "danger")
            return redirect(back)
        cur.execute("UPDATE time_slots SET is_booked=1 WHERE id=%s AND is_booked=0", (slot_id,))
        if cur.rowcount != 1:
            db.rollback()
            flash("Sorry, this slot was just booked by someone else.", "danger")
            return redirect(back)
        cur.execute("""INSERT INTO appointments (patient_id, doctor_id, slot_id, visit_type, reason)
                       VALUES (%s,%s,%s,%s,%s)""", (pid, locked["doctor_id"], slot_id, visit_type, reason))
        appt_id = cur.lastrowid
        if visit_type == "video":
            cur.execute("UPDATE appointments SET video_link=%s WHERE id=%s", (video_room_link(appt_id), appt_id))
        db.commit()
    except mysql.connector.IntegrityError:
        db.rollback()   # Layer 3: UNIQUE(active_slot_id) rejected a duplicate
        flash("This slot is already booked. Please choose another.", "danger")
        return redirect(back)
    except Exception:
        db.rollback()
        raise
    finally:
        cur.close()

    # ------------------------------ after commit: notifications
    when = f"{format_date(locked['slot_date'])} at {format_time(locked['start_time'])}"
    kind = "video consultation" if visit_type == "video" else "in-clinic visit"
    notify_all_channels(me(), "Appointment booked",
                        f"Your {kind} with {doctor['name']} is booked for {when}. Appointment no. MB-{appt_id:06d}.",
                        "/patient/appointments")
    notify(doctor["user_id"], "New appointment", f"{session['name']} booked a {kind} on {when}.",
           "/doctor/appointments")

    if pay_mode == "online":
        flash("Slot reserved! Complete the payment to confirm your visit.", "success")
        return redirect(url_for("payment.checkout", appt_id=appt_id))
    flash("Appointment booked! Pay at the clinic reception on arrival.", "success")
    return redirect(url_for("patient.appointments"))


# ================================================================ MY APPOINTMENTS
@patient_bp.route("/appointments")
@login_required("patient")
def appointments():
    rows = query_all(APPT_SELECT + " WHERE a.patient_id=%s ORDER BY s.slot_date DESC, s.start_time DESC",
                     (session["user_id"],))
    groups = {
        "upcoming": [a for a in rows if a["status"] == "booked" and a["is_future"]],
        "past": [a for a in rows if a["status"] == "completed" or (a["status"] == "booked" and not a["is_future"])],
        "cancelled": [a for a in rows if a["status"] == "cancelled"],
    }
    groups["upcoming"].reverse()   # soonest first
    return render_template("patient/appointments.html", groups=groups, tab=request.args.get("tab", "upcoming"))


@patient_bp.route("/appointments/<int:appt_id>/cancel", methods=["POST"])
@login_required("patient")
def cancel(appt_id):
    db = get_db()
    cur = db.cursor(dictionary=True)
    refunded = False
    try:
        db.start_transaction()
        cur.execute("""SELECT a.*, s.slot_date, s.start_time FROM appointments a JOIN time_slots s ON s.id=a.slot_id
                       WHERE a.id=%s AND a.patient_id=%s AND a.status='booked' FOR UPDATE""",
                    (appt_id, session["user_id"]))
        appt = cur.fetchone()
        if not appt or slot_start(appt["slot_date"], appt["start_time"]) <= datetime.now():
            db.rollback()
            flash("This appointment cannot be cancelled (not found, already started or not active).", "warning")
            return redirect(url_for("patient.appointments"))
        cur.execute("UPDATE appointments SET status='cancelled' WHERE id=%s", (appt_id,))
        cur.execute("UPDATE time_slots SET is_booked=0 WHERE id=%s", (appt["slot_id"],))   # free the slot
        if appt["payment_status"] == "paid":
            cur.execute("SELECT * FROM payments WHERE appointment_id=%s AND status='paid' ORDER BY id DESC LIMIT 1",
                        (appt_id,))
            pay = cur.fetchone()
            if pay and pay["method"] == "razorpay" and gateway.razorpay_enabled() \
                    and not (pay["gateway_payment_id"] or "pay_DEMO").startswith("pay_DEMO"):
                gateway.refund(pay["gateway_payment_id"])     # real test-mode refund
            cur.execute("UPDATE payments SET status='refunded' WHERE appointment_id=%s AND status='paid'", (appt_id,))
            cur.execute("UPDATE appointments SET payment_status='refunded' WHERE id=%s", (appt_id,))
            refunded = True
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        cur.close()

    a = own_appointment(appt_id)
    msg = f"Your appointment with {a['doctor_name']} on {format_date(a['slot_date'])} was cancelled."
    if refunded:
        msg += f" A refund of ₹{a['consultation_fee']:.0f} has been initiated (5-7 working days)."
    notify_all_channels(me(), "Appointment cancelled", msg, "/patient/appointments?tab=cancelled")
    notify(doctor_user(a["doctor_id"])["id"], "Appointment cancelled",
           f"{a['patient_name']} cancelled the {format_date(a['slot_date'])} {format_time(a['start_time'])} visit.",
           "/doctor/appointments")
    flash("Appointment cancelled." + (" Your payment will be refunded." if refunded else ""), "info")
    return redirect(url_for("patient.appointments", tab="cancelled"))


@patient_bp.route("/appointments/<int:appt_id>/reschedule", methods=["GET", "POST"])
@login_required("patient")
def reschedule(appt_id):
    a = own_appointment(appt_id)
    if a["status"] != "booked" or not a["is_future"]:
        flash("Only upcoming appointments can be rescheduled.", "warning")
        return redirect(url_for("patient.appointments"))

    if request.method == "GET":
        return render_template("patient/reschedule.html", a=a, slots=free_slots(a["doctor_id"], days=21))

    new_id = request.form.get("slot_id", type=int)
    db = get_db()
    cur = db.cursor(dictionary=True)
    try:
        db.start_transaction()
        cur.execute("SELECT * FROM appointments WHERE id=%s AND patient_id=%s AND status='booked' FOR UPDATE",
                    (appt_id, session["user_id"]))
        appt = cur.fetchone()
        cur.execute("SELECT * FROM time_slots WHERE id=%s AND doctor_id=%s FOR UPDATE", (new_id, a["doctor_id"]))
        new = cur.fetchone()
        error = None
        if not appt:
            error = "Appointment is no longer active."
        elif not new or new["is_booked"]:
            error = "That slot was just taken. Please choose another."
        elif slot_start(new["slot_date"], new["start_time"]) <= datetime.now():
            error = "Please choose a future slot."
        else:
            cur.execute("""SELECT a.id FROM appointments a JOIN time_slots s ON s.id=a.slot_id
                           WHERE a.patient_id=%s AND a.status='booked' AND a.id<>%s AND s.slot_date=%s
                             AND s.start_time < %s AND s.end_time > %s""",
                        (session["user_id"], appt_id, new["slot_date"], new["end_time"], new["start_time"]))
            if cur.fetchone():
                error = "You already have another appointment at that time."
        if not error:
            cur.execute("UPDATE time_slots SET is_booked=1 WHERE id=%s AND is_booked=0", (new_id,))
            if cur.rowcount != 1:
                error = "That slot was just taken. Please choose another."
        if error:
            db.rollback()
            flash(error, "danger")
            return redirect(url_for("patient.reschedule", appt_id=appt_id))
        cur.execute("UPDATE time_slots SET is_booked=0 WHERE id=%s", (appt["slot_id"],))
        cur.execute("UPDATE appointments SET slot_id=%s, reminder_sent=0 WHERE id=%s", (new_id, appt_id))
        db.commit()
    except mysql.connector.IntegrityError:
        db.rollback()
        flash("That slot was just taken. Please choose another.", "danger")
        return redirect(url_for("patient.reschedule", appt_id=appt_id))
    except Exception:
        db.rollback()
        raise
    finally:
        cur.close()

    when = f"{format_date(new['slot_date'])} at {format_time(new['start_time'])}"
    notify_all_channels(me(), "Appointment rescheduled",
                        f"Your appointment with {a['doctor_name']} has been moved to {when}.", "/patient/appointments")
    notify(doctor_user(a["doctor_id"])["id"], "Appointment rescheduled",
           f"{a['patient_name']} moved their visit to {when}.", "/doctor/appointments")
    flash(f"Rescheduled to {when}.", "success")
    return redirect(url_for("patient.appointments"))


@patient_bp.route("/appointments/<int:appt_id>/slip.pdf")
@login_required("patient")
def slip(appt_id):
    pdf = appointment_slip(own_appointment(appt_id))
    return Response(pdf, mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=MediBook-Appointment-MB{appt_id:06d}.pdf"})


# ================================================================ PRESCRIPTIONS
def load_prescription(appt_id):
    """Prescription + items for an appointment, or (None, [])."""
    rx = query_one(
        """SELECT rx.*, a.patient_id, a.doctor_id, s.slot_date, du.name AS doctor_name, d.specialization,
                  d.qualification, p.name AS patient_name, p.gender, p.blood_group, p.dob
           FROM prescriptions rx
           JOIN appointments a ON a.id = rx.appointment_id
           JOIN time_slots s ON s.id = a.slot_id
           JOIN doctors d ON d.id = a.doctor_id
           JOIN users du ON du.id = d.user_id
           JOIN users p ON p.id = a.patient_id
           WHERE rx.appointment_id = %s""", (appt_id,))
    items = query_all("SELECT * FROM prescription_items WHERE prescription_id=%s ORDER BY id", (rx["id"],)) if rx else []
    return rx, items


def can_view_prescription(rx):
    """Patient who owns it, the doctor who wrote it, or an admin."""
    role = session.get("role")
    return rx and ((role == "patient" and rx["patient_id"] == session["user_id"])
                   or (role == "doctor" and rx["doctor_id"] == session.get("doctor_id"))
                   or role == "admin")


@patient_bp.route("/prescription/<int:appt_id>")
@login_required("patient", "doctor", "admin")
def prescription(appt_id):
    rx, items = load_prescription(appt_id)
    if not can_view_prescription(rx):
        abort(404)
    return render_template("patient/prescription.html", rx=rx, items=items)


@patient_bp.route("/prescription/<int:appt_id>.pdf")
@login_required("patient", "doctor", "admin")
def prescription_download(appt_id):
    rx, items = load_prescription(appt_id)
    if not can_view_prescription(rx):
        abort(404)
    return Response(prescription_pdf(rx, items), mimetype="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=Prescription-MB{appt_id:06d}.pdf"})


# ================================================================ REVIEWS
@patient_bp.route("/appointments/<int:appt_id>/review", methods=["GET", "POST"])
@login_required("patient")
def review(appt_id):
    a = own_appointment(appt_id)
    if a["status"] != "completed":
        flash("You can review a doctor after your visit is completed.", "warning")
        return redirect(url_for("patient.appointments"))
    existing = query_one("SELECT * FROM reviews WHERE appointment_id=%s", (appt_id,))
    if request.method == "POST":
        rating = request.form.get("rating", type=int)
        comment = request.form.get("comment", "").strip()[:500]
        if rating not in range(1, 6):
            flash("Please choose a rating from 1 to 5 stars.", "danger")
            return redirect(request.url)
        if existing:
            execute("UPDATE reviews SET rating=%s, comment=%s WHERE id=%s", (rating, comment, existing["id"]))
        else:
            execute("""INSERT INTO reviews (appointment_id, patient_id, doctor_id, rating, comment)
                       VALUES (%s,%s,%s,%s,%s)""", (appt_id, session["user_id"], a["doctor_id"], rating, comment))
            notify(doctor_user(a["doctor_id"])["id"], "New review",
                   f"{a['patient_name']} rated you {rating}/5.", f"/doctors/{a['doctor_id']}")
        flash("Thank you for your feedback!", "success")
        return redirect(url_for("patient.appointments", tab="past"))
    return render_template("patient/review.html", a=a, existing=existing)
