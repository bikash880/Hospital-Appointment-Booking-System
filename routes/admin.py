"""
routes/admin.py - Admin module:
    dashboard with charts, doctors, departments, patients, appointments,
    payments (+refund), reviews (moderation), announcements, health blog,
    contact messages + email/SMS log, reports with Excel / PDF export.
"""
from datetime import date, timedelta

import mysql.connector
from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from db import execute, get_db, query_all, query_one, query_value
from routes.auth import password_problems
from routes.patient import APPT_SELECT
from services import payments as gateway
from services.doctors import get_doctor
from services.excel import report_xlsx
from services.helpers import save_upload, slugify
from services.notify import notify, notify_all_channels
from services.pdfs import report_pdf
from services.security import login_required

admin_bp = Blueprint("admin", __name__)

ICONS = ["heart-pulse", "universal-access", "balloon-heart", "droplet-half", "lightning-charge",
         "clipboard2-pulse", "gender-female", "ear", "eye", "lungs", "capsule", "bandaid", "hospital",
         "virus", "prescription2", "activity"]


def _date_range(default_days=30):
    """?start=&end= from the URL; default = last 30 days up to today."""
    today = date.today()
    try:
        start = date.fromisoformat(request.args.get("start", ""))
    except ValueError:
        start = today - timedelta(days=default_days)
    try:
        end = date.fromisoformat(request.args.get("end", ""))
    except ValueError:
        end = today
    return (start, end) if start <= end else (end, start)


# ================================================================ DASHBOARD
@admin_bp.route("/dashboard")
@login_required("admin")
def dashboard():
    stats = query_one(
        """SELECT (SELECT COUNT(*) FROM users WHERE role='patient') patients,
                  (SELECT COUNT(*) FROM doctors d JOIN users u ON u.id=d.user_id WHERE u.is_active=1) doctors,
                  (SELECT COUNT(*) FROM departments) departments,
                  (SELECT COUNT(*) FROM appointments a JOIN time_slots s ON s.id=a.slot_id
                     WHERE s.slot_date=CURDATE() AND a.status<>'cancelled') today,
                  (SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid'
                     AND created_at >= CURDATE() - INTERVAL 30 DAY) revenue_30,
                  (SELECT COUNT(*) FROM contact_messages WHERE is_read=0) unread_messages""")
    status = {r["status"]: r["n"] for r in query_all(
        """SELECT a.status, COUNT(*) n FROM appointments a JOIN time_slots s ON s.id=a.slot_id
           WHERE s.slot_date >= CURDATE() - INTERVAL 30 DAY GROUP BY a.status""")}

    # ---- chart data (each chart = one series) ----
    daily = query_all(
        """SELECT s.slot_date AS day, COUNT(*) AS n FROM appointments a JOIN time_slots s ON s.id=a.slot_id
           WHERE a.status<>'cancelled' AND s.slot_date BETWEEN CURDATE() - INTERVAL 29 DAY AND CURDATE() + INTERVAL 7 DAY
           GROUP BY s.slot_date ORDER BY s.slot_date""")
    counts = {r["day"]: r["n"] for r in daily}
    days = [date.today() - timedelta(days=29) + timedelta(days=i) for i in range(37)]
    chart_daily = {"labels": [d.strftime("%d %b") for d in days], "data": [counts.get(d, 0) for d in days],
                   "today_index": 29}

    monthly = query_all(
        """SELECT DATE_FORMAT(created_at, %s) ym, DATE_FORMAT(MIN(created_at), %s) label, SUM(amount) amount
           FROM payments WHERE status='paid' AND created_at >= DATE_FORMAT(CURDATE() - INTERVAL 5 MONTH, %s)
           GROUP BY ym ORDER BY ym""", ("%Y-%m", "%b %Y", "%Y-%m-01"))
    chart_revenue = {"labels": [m["label"] for m in monthly], "data": [float(m["amount"]) for m in monthly]}

    top = query_all(
        """SELECT u.name, dep.name AS department, COUNT(a.id) n FROM appointments a
           JOIN time_slots s ON s.id=a.slot_id JOIN doctors d ON d.id=a.doctor_id
           JOIN users u ON u.id=d.user_id JOIN departments dep ON dep.id=d.department_id
           WHERE a.status='completed' AND s.slot_date >= CURDATE() - INTERVAL 30 DAY
           GROUP BY d.id, u.name, dep.name ORDER BY n DESC LIMIT 5""")
    chart_top = {"labels": [t["name"] for t in top], "data": [t["n"] for t in top]}

    recent = query_all(APPT_SELECT + " ORDER BY a.created_at DESC LIMIT 8")
    return render_template("admin/dashboard.html", stats=stats, status=status, chart_daily=chart_daily,
                           chart_revenue=chart_revenue, chart_top=chart_top, top=top, recent=recent)


# ================================================================ DOCTORS
@admin_bp.route("/doctors")
@login_required("admin")
def doctors():
    q = request.args.get("q", "").strip()
    rows = query_all(
        """SELECT d.*, u.name, u.email, u.phone, u.is_active, u.photo, dep.name AS department,
                  (SELECT ROUND(AVG(rating),1) FROM reviews r WHERE r.doctor_id=d.id AND r.is_approved=1) rating,
                  (SELECT COUNT(*) FROM appointments a WHERE a.doctor_id=d.id AND a.status='completed') visits
           FROM doctors d JOIN users u ON u.id=d.user_id JOIN departments dep ON dep.id=d.department_id
           WHERE u.name LIKE %s OR d.specialization LIKE %s OR dep.name LIKE %s ORDER BY u.name""",
        (f"%{q}%",) * 3)
    return render_template("admin/doctors.html", doctors=rows, q=q)


def _doctor_form(require_password):
    f = {k: request.form.get(k, "").strip() for k in
         ("name", "email", "phone", "department_id", "specialization", "qualification",
          "experience_years", "consultation_fee", "bio", "languages")}
    f["email"] = f["email"].lower()
    f["password"] = request.form.get("password", "")
    f["video_consult"] = 1 if request.form.get("video_consult") else 0
    errors = []
    if len(f["name"]) < 3:
        errors.append("Name must be at least 3 characters.")
    if "@" not in f["email"]:
        errors.append("Valid email is required.")
    if not (f["phone"].isdigit() and len(f["phone"]) == 10):
        errors.append("Phone must be 10 digits.")
    if (require_password or f["password"]) and (problem := password_problems(f["password"])):
        errors.append(problem)
    if not f["department_id"].isdigit():
        errors.append("Select a department.")
    if not f["specialization"]:
        errors.append("Specialization is required.")
    try:
        if int(f["experience_years"] or 0) < 0 or float(f["consultation_fee"] or 0) < 0:
            raise ValueError
    except ValueError:
        errors.append("Experience and fee must be non-negative numbers.")
    return f, errors


@admin_bp.route("/doctors/add", methods=["GET", "POST"])
@admin_bp.route("/doctors/<int:doctor_id>/edit", methods=["GET", "POST"])
@login_required("admin")
def doctor_form(doctor_id=None):
    departments = query_all("SELECT id, name FROM departments ORDER BY name")
    doctor = get_doctor(doctor_id, active_only=False) if doctor_id else None
    if doctor_id and not doctor:
        abort(404)
    if request.method == "POST":
        f, errors = _doctor_form(require_password=doctor is None)
        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("admin/doctor_form.html", form=f, departments=departments, doctor=doctor)
        photo = save_upload(request.files.get("photo"), "doctor") if request.files.get("photo") else None
        db = get_db()
        cur = db.cursor()
        try:
            db.start_transaction()   # users + doctors rows succeed or fail together
            if doctor:
                cur.execute("UPDATE users SET name=%s, email=%s, phone=%s WHERE id=%s",
                            (f["name"], f["email"], f["phone"], doctor["user_id"]))
                if f["password"]:
                    cur.execute("UPDATE users SET password_hash=%s WHERE id=%s",
                                (generate_password_hash(f["password"]), doctor["user_id"]))
                if photo:
                    cur.execute("UPDATE users SET photo=%s WHERE id=%s", (photo, doctor["user_id"]))
                cur.execute("""UPDATE doctors SET department_id=%s, specialization=%s, qualification=%s,
                               experience_years=%s, consultation_fee=%s, bio=%s, languages=%s, video_consult=%s
                               WHERE id=%s""",
                            (f["department_id"], f["specialization"], f["qualification"], f["experience_years"] or 0,
                             f["consultation_fee"] or 0, f["bio"], f["languages"], f["video_consult"], doctor_id))
            else:
                cur.execute("""INSERT INTO users (name, email, phone, password_hash, role, email_verified, photo)
                               VALUES (%s,%s,%s,%s,'doctor',1,%s)""",
                            (f["name"], f["email"], f["phone"], generate_password_hash(f["password"]), photo))
                cur.execute("""INSERT INTO doctors (user_id, department_id, specialization, qualification,
                               experience_years, consultation_fee, bio, languages, video_consult)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                            (cur.lastrowid, f["department_id"], f["specialization"], f["qualification"],
                             f["experience_years"] or 0, f["consultation_fee"] or 0, f["bio"], f["languages"],
                             f["video_consult"]))
            db.commit()
        except mysql.connector.IntegrityError:
            db.rollback()
            flash("That email is already registered to another account.", "danger")
            return render_template("admin/doctor_form.html", form=f, departments=departments, doctor=doctor)
        finally:
            cur.close()
        flash(f"Doctor {f['name']} {'updated' if doctor else 'added - they can log in now'}.", "success")
        return redirect(url_for("admin.doctors"))

    form = dict(doctor) if doctor else {"video_consult": 1, "languages": "English, Hindi"}
    if doctor:
        form["department_id"] = str(doctor["department_id"])
    return render_template("admin/doctor_form.html", form=form, departments=departments, doctor=doctor)


@admin_bp.route("/doctors/<int:doctor_id>/toggle", methods=["POST"])
@login_required("admin")
def toggle_doctor(doctor_id):
    """Soft delete: inactive doctors are hidden and cannot log in; history is kept."""
    execute("UPDATE users u JOIN doctors d ON d.user_id=u.id SET u.is_active = 1 - u.is_active WHERE d.id=%s",
            (doctor_id,))
    flash("Doctor status changed.", "info")
    return redirect(url_for("admin.doctors"))


# ================================================================ DEPARTMENTS
@admin_bp.route("/departments", methods=["GET", "POST"])
@login_required("admin")
def departments():
    if request.method == "POST":
        dep_id = request.form.get("id", type=int)
        name, desc = request.form.get("name", "").strip(), request.form.get("description", "").strip()[:255]
        icon = request.form.get("icon") if request.form.get("icon") in ICONS else "hospital"
        if len(name) < 2:
            flash("Department name is required.", "danger")
        else:
            try:
                if dep_id:
                    execute("UPDATE departments SET name=%s, description=%s, icon=%s WHERE id=%s",
                            (name, desc, icon, dep_id))
                    flash("Department updated.", "success")
                else:
                    execute("INSERT INTO departments (name, description, icon) VALUES (%s,%s,%s)", (name, desc, icon))
                    flash(f"Department '{name}' added.", "success")
            except mysql.connector.IntegrityError:
                flash("A department with that name already exists.", "danger")
        return redirect(url_for("admin.departments"))
    rows = query_all("""SELECT dep.*, COUNT(d.id) doctor_count FROM departments dep
                        LEFT JOIN doctors d ON d.department_id=dep.id
                        GROUP BY dep.id, dep.name, dep.description, dep.icon ORDER BY dep.name""")
    return render_template("admin/departments.html", departments=rows, icons=ICONS)


@admin_bp.route("/departments/<int:dep_id>/delete", methods=["POST"])
@login_required("admin")
def delete_department(dep_id):
    try:
        execute("DELETE FROM departments WHERE id=%s", (dep_id,))
        flash("Department deleted.", "info")
    except mysql.connector.IntegrityError:
        flash("Cannot delete: doctors are still assigned to this department.", "danger")
    return redirect(url_for("admin.departments"))


# ================================================================ PATIENTS
@admin_bp.route("/patients")
@login_required("admin")
def patients():
    q = request.args.get("q", "").strip()
    rows = query_all(
        """SELECT u.*, (SELECT COUNT(*) FROM appointments a WHERE a.patient_id=u.id) appts,
                  (SELECT COALESCE(SUM(p.amount),0) FROM payments p JOIN appointments a ON a.id=p.appointment_id
                     WHERE a.patient_id=u.id AND p.status='paid') spent
           FROM users u WHERE u.role='patient' AND (u.name LIKE %s OR u.email LIKE %s OR u.phone LIKE %s)
           ORDER BY u.created_at DESC""", (f"%{q}%",) * 3)
    return render_template("admin/patients.html", patients=rows, q=q)


@admin_bp.route("/patients/<int:patient_id>")
@login_required("admin")
def patient_detail(patient_id):
    patient = query_one("SELECT * FROM users WHERE id=%s AND role='patient'", (patient_id,))
    if not patient:
        abort(404)
    history = query_all("SELECT * FROM medical_history WHERE patient_id=%s ORDER BY entry_type", (patient_id,))
    appts = query_all(APPT_SELECT + " WHERE a.patient_id=%s ORDER BY s.slot_date DESC", (patient_id,))
    return render_template("admin/patient_detail.html", patient=patient, history=history, appts=appts)


@admin_bp.route("/patients/<int:patient_id>/toggle", methods=["POST"])
@login_required("admin")
def toggle_patient(patient_id):
    execute("UPDATE users SET is_active = 1 - is_active WHERE id=%s AND role='patient'", (patient_id,))
    flash("Patient account status changed.", "info")
    return redirect(request.referrer or url_for("admin.patients"))


# ================================================================ APPOINTMENTS
@admin_bp.route("/appointments")
@login_required("admin")
def appointments():
    start, end = _date_range()
    end = max(end, date.today() + timedelta(days=7)) if not request.args.get("end") else end
    f = {k: request.args.get(k, "") for k in ("status", "visit", "payment", "q")}
    sql, params = APPT_SELECT + " WHERE s.slot_date BETWEEN %s AND %s", [start, end]
    if f["status"] in ("booked", "completed", "cancelled"):
        sql += " AND a.status=%s"
        params.append(f["status"])
    if f["visit"] in ("clinic", "video"):
        sql += " AND a.visit_type=%s"
        params.append(f["visit"])
    if f["payment"] in ("paid", "unpaid", "refunded"):
        sql += " AND a.payment_status=%s"
        params.append(f["payment"])
    if f["q"]:
        sql += " AND (p.name LIKE %s OR du.name LIKE %s)"
        params += [f"%{f['q']}%"] * 2
    rows = query_all(sql + " ORDER BY s.slot_date DESC, s.start_time LIMIT 500", tuple(params))
    return render_template("admin/appointments.html", appointments=rows, start=start, end=end, f=f)


# ================================================================ PAYMENTS
@admin_bp.route("/payments")
@login_required("admin")
def payments():
    start, end = _date_range()
    f = {k: request.args.get(k, "") for k in ("status", "method")}
    sql = """SELECT p.*, u.name AS patient_name, du.name AS doctor_name, a.status AS appt_status
             FROM payments p JOIN appointments a ON a.id=p.appointment_id JOIN users u ON u.id=a.patient_id
             JOIN doctors d ON d.id=a.doctor_id JOIN users du ON du.id=d.user_id
             WHERE DATE(p.created_at) BETWEEN %s AND %s"""
    params = [start, end]
    if f["status"] in ("created", "paid", "failed", "refunded"):
        sql += " AND p.status=%s"
        params.append(f["status"])
    if f["method"] in ("razorpay", "demo", "cash"):
        sql += " AND p.method=%s"
        params.append(f["method"])
    rows = query_all(sql + " ORDER BY p.created_at DESC LIMIT 500", tuple(params))
    totals = {"paid": sum(float(r["amount"]) for r in rows if r["status"] == "paid"),
              "refunded": sum(float(r["amount"]) for r in rows if r["status"] == "refunded"),
              "count": len(rows)}
    return render_template("admin/payments.html", payments=rows, totals=totals, start=start, end=end, f=f)


@admin_bp.route("/payments/<int:pay_id>/refund", methods=["POST"])
@login_required("admin")
def refund_payment(pay_id):
    pay = query_one("SELECT * FROM payments WHERE id=%s AND status='paid'", (pay_id,))
    if not pay:
        flash("Only successful payments can be refunded.", "warning")
        return redirect(url_for("admin.payments"))
    if pay["method"] == "razorpay" and gateway.razorpay_enabled() and \
            not (pay["gateway_payment_id"] or "pay_DEMO").startswith("pay_DEMO"):
        gateway.refund(pay["gateway_payment_id"])
    execute("UPDATE payments SET status='refunded' WHERE id=%s", (pay_id,))
    execute("UPDATE appointments SET payment_status='refunded' WHERE id=%s", (pay["appointment_id"],))
    patient = query_one("SELECT u.* FROM appointments a JOIN users u ON u.id=a.patient_id WHERE a.id=%s",
                        (pay["appointment_id"],))
    notify_all_channels(patient, "Refund processed",
                        f"A refund of ₹{pay['amount']:.0f} for appointment MB-{pay['appointment_id']:06d} has been processed.",
                        "/patient/appointments", sms=False)
    flash("Payment marked as refunded and the patient was notified.", "success")
    return redirect(request.referrer or url_for("admin.payments"))


# ================================================================ REVIEWS
@admin_bp.route("/reviews")
@login_required("admin")
def reviews():
    show = request.args.get("show", "")
    sql = """SELECT r.*, p.name AS patient_name, du.name AS doctor_name FROM reviews r
             JOIN users p ON p.id=r.patient_id JOIN doctors d ON d.id=r.doctor_id JOIN users du ON du.id=d.user_id"""
    if show == "hidden":
        sql += " WHERE r.is_approved=0"
    elif show == "low":
        sql += " WHERE r.rating <= 2"
    rows = query_all(sql + " ORDER BY r.created_at DESC LIMIT 300")
    return render_template("admin/reviews.html", reviews=rows, show=show)


@admin_bp.route("/reviews/<int:review_id>/toggle", methods=["POST"])
@login_required("admin")
def toggle_review(review_id):
    execute("UPDATE reviews SET is_approved = 1 - is_approved WHERE id=%s", (review_id,))
    flash("Review visibility changed.", "info")
    return redirect(request.referrer or url_for("admin.reviews"))


@admin_bp.route("/reviews/<int:review_id>/delete", methods=["POST"])
@login_required("admin")
def delete_review(review_id):
    execute("DELETE FROM reviews WHERE id=%s", (review_id,))
    flash("Review deleted.", "info")
    return redirect(request.referrer or url_for("admin.reviews"))


# ================================================================ ANNOUNCEMENTS
@admin_bp.route("/announcements", methods=["GET", "POST"])
@login_required("admin")
def announcements():
    if request.method == "POST":
        title, body = request.form.get("title", "").strip(), request.form.get("body", "").strip()
        audience = request.form.get("audience") if request.form.get("audience") in ("all", "patient", "doctor") else "all"
        if len(title) < 3 or len(body) < 5:
            flash("Title and message are required.", "danger")
        else:
            execute("INSERT INTO announcements (title, body, audience) VALUES (%s,%s,%s)",
                    (title[:150], body[:500], audience))
            # push an in-app notification to the target audience
            roles = ("patient", "doctor") if audience == "all" else (audience,)
            for u in query_all("SELECT id FROM users WHERE is_active=1 AND role IN (" +
                               ",".join(["%s"] * len(roles)) + ")", roles):
                notify(u["id"], "📢 " + title[:110], body[:255])
            flash("Announcement published and users notified.", "success")
        return redirect(url_for("admin.announcements"))
    rows = query_all("SELECT * FROM announcements ORDER BY created_at DESC")
    return render_template("admin/announcements.html", announcements=rows)


@admin_bp.route("/announcements/<int:ann_id>/<action>", methods=["POST"])
@login_required("admin")
def announcement_action(ann_id, action):
    if action == "toggle":
        execute("UPDATE announcements SET is_active = 1 - is_active WHERE id=%s", (ann_id,))
    elif action == "delete":
        execute("DELETE FROM announcements WHERE id=%s", (ann_id,))
    return redirect(url_for("admin.announcements"))


# ================================================================ BLOG
@admin_bp.route("/blog")
@login_required("admin")
def blog():
    rows = query_all("SELECT b.*, u.name AS author FROM blog_posts b LEFT JOIN users u ON u.id=b.author_id "
                     "ORDER BY b.created_at DESC")
    return render_template("admin/blog.html", posts=rows)


@admin_bp.route("/blog/new", methods=["GET", "POST"])
@admin_bp.route("/blog/<int:post_id>/edit", methods=["GET", "POST"])
@login_required("admin")
def blog_form(post_id=None):
    post = query_one("SELECT * FROM blog_posts WHERE id=%s", (post_id,)) if post_id else None
    if post_id and not post:
        abort(404)
    authors = query_all("SELECT u.id, u.name FROM users u WHERE u.role IN ('doctor','admin') AND u.is_active=1 ORDER BY u.name")
    if request.method == "POST":
        f = {k: request.form.get(k, "").strip() for k in ("title", "category", "summary", "content", "icon", "author_id")}
        f["published"] = 1 if request.form.get("published") else 0
        if len(f["title"]) < 5 or len(f["summary"]) < 10 or len(f["content"]) < 50 or not f["category"]:
            flash("Title (5+), category, summary (10+) and content (50+ characters) are required.", "danger")
            return render_template("admin/blog_form.html", form=f, post=post, icons=ICONS, authors=authors)
        icon = f["icon"] if f["icon"] in ICONS else "journal-medical"
        author = int(f["author_id"]) if f["author_id"].isdigit() else None
        if post:
            execute("""UPDATE blog_posts SET title=%s, category=%s, summary=%s, content=%s, icon=%s, author_id=%s,
                       published=%s WHERE id=%s""",
                    (f["title"], f["category"], f["summary"][:300], f["content"], icon, author, f["published"], post_id))
        else:
            slug = slugify(f["title"])
            if query_one("SELECT id FROM blog_posts WHERE slug=%s", (slug,)):
                slug = f"{slug}-{date.today():%Y%m%d}"
            execute("""INSERT INTO blog_posts (title, slug, category, summary, content, icon, author_id, published)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (f["title"], slug, f["category"], f["summary"][:300], f["content"], icon, author, f["published"]))
        flash("Blog post saved.", "success")
        return redirect(url_for("admin.blog"))
    return render_template("admin/blog_form.html", form=post or {"published": 1, "icon": "journal-medical"},
                           post=post, icons=ICONS, authors=authors)


@admin_bp.route("/blog/<int:post_id>/delete", methods=["POST"])
@login_required("admin")
def delete_post(post_id):
    execute("DELETE FROM blog_posts WHERE id=%s", (post_id,))
    flash("Post deleted.", "info")
    return redirect(url_for("admin.blog"))


# ================================================================ MESSAGES
@admin_bp.route("/messages")
@login_required("admin")
def messages():
    contact = query_all("SELECT * FROM contact_messages ORDER BY created_at DESC LIMIT 200")
    log = query_all("SELECT * FROM message_log ORDER BY id DESC LIMIT 200")
    return render_template("admin/messages.html", contact=contact, log=log, tab=request.args.get("tab", "contact"))


@admin_bp.route("/messages/<int:msg_id>/read", methods=["POST"])
@login_required("admin")
def read_message(msg_id):
    execute("UPDATE contact_messages SET is_read=1 WHERE id=%s", (msg_id,))
    return redirect(url_for("admin.messages"))


# ================================================================ REPORTS
def _report_data(start, end):
    rng = (start, end)
    in_range = """(SELECT a.doctor_id, a.status, a.payment_status, d2.consultation_fee AS fee FROM appointments a
                   JOIN time_slots s ON s.id=a.slot_id JOIN doctors d2 ON d2.id=a.doctor_id
                   WHERE s.slot_date BETWEEN %s AND %s) x"""
    summary = query_one(
        """SELECT COUNT(*) total, COALESCE(SUM(a.status='booked'),0) booked,
                  COALESCE(SUM(a.status='completed'),0) completed, COALESCE(SUM(a.status='cancelled'),0) cancelled,
                  COALESCE(SUM(a.visit_type='video' AND a.status<>'cancelled'),0) video,
                  COALESCE(SUM(CASE WHEN a.payment_status='paid' THEN d.consultation_fee END),0) revenue
           FROM appointments a JOIN time_slots s ON s.id=a.slot_id JOIN doctors d ON d.id=a.doctor_id
           WHERE s.slot_date BETWEEN %s AND %s""", rng)
    by_department = query_all(
        f"""SELECT dep.name, COUNT(x.status) total, COALESCE(SUM(x.status='completed'),0) completed,
                   COALESCE(SUM(x.status='cancelled'),0) cancelled,
                   COALESCE(SUM(CASE WHEN x.payment_status='paid' THEN x.fee END),0) revenue
            FROM departments dep LEFT JOIN doctors d ON d.department_id=dep.id
            LEFT JOIN {in_range} ON x.doctor_id=d.id
            GROUP BY dep.id, dep.name ORDER BY revenue DESC, total DESC""", rng)
    by_doctor = query_all(
        f"""SELECT u.name, dep.name department, COUNT(x.status) total, COALESCE(SUM(x.status='completed'),0) completed,
                   COALESCE(SUM(CASE WHEN x.payment_status='paid' THEN x.fee END),0) revenue,
                   (SELECT AVG(rating) FROM reviews r WHERE r.doctor_id=d.id AND r.is_approved=1) rating
            FROM doctors d JOIN users u ON u.id=d.user_id JOIN departments dep ON dep.id=d.department_id
            LEFT JOIN {in_range} ON x.doctor_id=d.id
            GROUP BY d.id, u.name, dep.name ORDER BY revenue DESC, total DESC""", rng)
    return summary, by_department, by_doctor


@admin_bp.route("/reports")
@login_required("admin")
def reports():
    start, end = _date_range()
    summary, by_department, by_doctor = _report_data(start, end)
    return render_template("admin/reports.html", start=start, end=end, summary=summary,
                           by_department=by_department, by_doctor=by_doctor)


@admin_bp.route("/reports/export.<fmt>")
@login_required("admin")
def export_report(fmt):
    start, end = _date_range()
    summary, by_department, by_doctor = _report_data(start, end)
    name = f"MediBook-Report-{start}-to-{end}"
    if fmt == "pdf":
        return Response(report_pdf(start, end, summary, by_department, by_doctor), mimetype="application/pdf",
                        headers={"Content-Disposition": f"attachment; filename={name}.pdf"})
    if fmt == "xlsx":
        appts = query_all(APPT_SELECT + " WHERE s.slot_date BETWEEN %s AND %s ORDER BY s.slot_date, s.start_time",
                          (start, end))
        pays = query_all("""SELECT p.*, u.name AS patient_name FROM payments p JOIN appointments a ON a.id=p.appointment_id
                            JOIN users u ON u.id=a.patient_id WHERE DATE(p.created_at) BETWEEN %s AND %s
                            ORDER BY p.created_at""", (start, end))
        return Response(report_xlsx(start, end, summary, by_department, by_doctor, appts, pays),
                        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f"attachment; filename={name}.xlsx"})
    abort(404)
