"""
routes/main.py - Public website and shared endpoints:
    home (hero, about, departments, doctors, testimonials, blog, FAQ, contact + map),
    doctor search & profile, departments, health blog, global search,
    contact form, chatbot API, notifications, doctor avatar images.
"""
import re

from flask import (Blueprint, Response, abort, flash, jsonify, redirect, render_template,
                   request, session, url_for)

from db import execute, query_all, query_one, query_value
from services.avatar import doctor_svg
from services.chatbot import reply as chatbot_reply
from services.doctors import free_slots, get_doctor, search_doctors, top_doctors
from services.notify import notify
from services.security import login_required, safe_next

main_bp = Blueprint("main", __name__)

# Shown on the home page FAQ accordion (and used by the chatbot's topics)
FAQS = [
    ("How do I book an appointment?",
     "Search for a doctor, pick a free time slot, choose an in-clinic or video visit and confirm. "
     "You receive an email/SMS confirmation and can download a PDF appointment slip."),
    ("Can I cancel or reschedule?",
     "Yes. From My Appointments you can cancel or reschedule any upcoming appointment before it starts. "
     "Online payments are refunded automatically on cancellation."),
    ("How do video consultations work?",
     "Choose 'Video' while booking and pay online. A secure meeting link (no app install needed) appears in "
     "My Appointments and in your confirmation email. Join 5 minutes early."),
    ("What payment methods are accepted?",
     "UPI, debit/credit cards and net banking through Razorpay, or cash at the clinic for in-clinic visits."),
    ("Is my medical data safe?",
     "Your data is visible only to you, the doctors you consult and authorised staff. Passwords are encrypted "
     "and every page is protected by role-based access control."),
    ("Where can I find my prescription?",
     "After your visit the doctor's digital prescription appears under My Appointments, where you can view "
     "it or download it as a PDF."),
]


# ---------------------------------------------------------------- template helpers
@main_bp.app_template_global()
def doctor_photo(d):
    """URL of a doctor's photo: uploaded file, else the generated SVG avatar."""
    if d.get("photo"):
        return url_for("static", filename="uploads/" + d["photo"])
    return url_for("main.doctor_avatar", doctor_id=d.get("doctor_id") or d["id"])


@main_bp.app_template_global()
def user_photo(u):
    return url_for("static", filename="uploads/" + u["photo"]) if u and u.get("photo") else None


# ---------------------------------------------------------------- pages
@main_bp.route("/")
def index():
    stats = query_one(
        """SELECT (SELECT COUNT(*) FROM doctors d JOIN users u ON u.id=d.user_id WHERE u.is_active=1) AS doctors,
                  (SELECT COUNT(*) FROM departments) AS departments,
                  (SELECT COUNT(*) FROM users WHERE role='patient') AS patients,
                  (SELECT COUNT(*) FROM appointments WHERE status='completed') AS consultations,
                  (SELECT ROUND(AVG(rating), 1) FROM reviews WHERE is_approved=1) AS avg_rating""")
    departments = query_all(
        """SELECT dep.*, COUNT(d.id) AS doctor_count FROM departments dep
           LEFT JOIN doctors d ON d.department_id = dep.id
           GROUP BY dep.id, dep.name, dep.description, dep.icon ORDER BY dep.name""")
    testimonials = query_all(
        """SELECT r.rating, r.comment, r.created_at, p.name AS patient_name, du.name AS doctor_name,
                  dep.name AS department
           FROM reviews r
           JOIN users p ON p.id = r.patient_id
           JOIN doctors d ON d.id = r.doctor_id
           JOIN users du ON du.id = d.user_id
           JOIN departments dep ON dep.id = d.department_id
           WHERE r.id IN (SELECT MAX(id) FROM reviews              -- latest 5-star review per patient
                          WHERE is_approved = 1 AND rating = 5 AND comment <> '' GROUP BY patient_id)
           ORDER BY r.created_at DESC LIMIT 6""")
    posts = query_all("SELECT * FROM blog_posts WHERE published=1 ORDER BY created_at DESC LIMIT 3")
    announcements = query_all(
        "SELECT * FROM announcements WHERE is_active=1 AND audience IN ('all','patient') ORDER BY id DESC LIMIT 2")
    return render_template("public/index.html", stats=stats, departments=departments,
                           doctors=top_doctors(6), testimonials=testimonials, posts=posts,
                           faqs=FAQS, announcements=announcements)


@main_bp.route("/departments")
def departments():
    rows = query_all(
        """SELECT dep.*, COUNT(u.id) AS doctor_count FROM departments dep
           LEFT JOIN doctors d ON d.department_id = dep.id
           LEFT JOIN users u ON u.id = d.user_id AND u.is_active = 1
           GROUP BY dep.id, dep.name, dep.description, dep.icon ORDER BY dep.name""")
    return render_template("public/departments.html", departments=rows)


@main_bp.route("/doctors")
def doctors():
    """Search + filters: name/specialization, department, max fee, min rating,
    availability (today / this week / a date), video visits, sort order."""
    filters = {k: request.args.get(k, "").strip() for k in
               ("q", "department", "max_fee", "min_rating", "availability", "date", "visit", "sort")}
    if filters["availability"] == "date" and filters["date"]:
        filters["availability"] = filters["date"]
    rows = search_doctors(filters)
    filters["availability"] = request.args.get("availability", "")
    departments = query_all("SELECT id, name FROM departments ORDER BY name")
    fee_max = query_value("SELECT MAX(consultation_fee) FROM doctors", default=1000)
    return render_template("public/doctors.html", doctors=rows, departments=departments,
                           f=filters, fee_max=int(fee_max))


@main_bp.route("/doctors/<int:doctor_id>")
def doctor_profile(doctor_id):
    doctor = get_doctor(doctor_id)
    if not doctor:
        abort(404)
    reviews = query_all(
        """SELECT r.rating, r.comment, r.created_at, p.name AS patient_name FROM reviews r
           JOIN users p ON p.id = r.patient_id
           WHERE r.doctor_id = %s AND r.is_approved = 1 ORDER BY r.created_at DESC LIMIT 10""", (doctor_id,))
    breakdown = {row["rating"]: row["n"] for row in query_all(
        "SELECT rating, COUNT(*) n FROM reviews WHERE doctor_id=%s AND is_approved=1 GROUP BY rating", (doctor_id,))}
    leaves = query_all(
        "SELECT leave_date, reason FROM doctor_leaves WHERE doctor_id=%s AND leave_date >= CURDATE() ORDER BY leave_date",
        (doctor_id,))
    return render_template("public/doctor_profile.html", doctor=doctor, reviews=reviews,
                           breakdown=breakdown, slots=free_slots(doctor_id), leaves=leaves)


@main_bp.route("/avatar/doctor/<int:doctor_id>.svg")
def doctor_avatar(doctor_id):
    d = query_one("SELECT u.name, u.gender FROM doctors d JOIN users u ON u.id=d.user_id WHERE d.id=%s", (doctor_id,))
    if not d:
        abort(404)
    resp = Response(doctor_svg(doctor_id, d["name"], d["gender"]), mimetype="image/svg+xml")
    resp.cache_control.max_age = 86400
    return resp


@main_bp.route("/favicon.ico")
def favicon():
    """Browsers request /favicon.ico directly (e.g. when a PDF opens in a tab)."""
    svg = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='8' "
           "fill='#0b6bcb'/><path d='M13 7h6v6h6v6h-6v6h-6v-6H7v-6h6z' fill='white'/></svg>")
    resp = Response(svg, mimetype="image/svg+xml")
    resp.cache_control.max_age = 604800
    return resp


@main_bp.route("/blog")
def blog():
    category = request.args.get("category", "")
    sql, params = "SELECT b.*, u.name AS author FROM blog_posts b LEFT JOIN users u ON u.id=b.author_id WHERE b.published=1", []
    if category:
        sql += " AND b.category=%s"
        params.append(category)
    posts = query_all(sql + " ORDER BY b.created_at DESC", tuple(params))
    categories = [r["category"] for r in query_all(
        "SELECT DISTINCT category FROM blog_posts WHERE published=1 ORDER BY category")]
    return render_template("public/blog.html", posts=posts, categories=categories, category=category)


@main_bp.route("/blog/<slug>")
def blog_post(slug):
    post = query_one("""SELECT b.*, u.name AS author FROM blog_posts b LEFT JOIN users u ON u.id=b.author_id
                        WHERE b.slug=%s AND b.published=1""", (slug,))
    if not post:
        abort(404)
    related = query_all("SELECT title, slug, icon, category FROM blog_posts WHERE published=1 AND id<>%s "
                        "ORDER BY category=%s DESC, created_at DESC LIMIT 3", (post["id"], post["category"]))
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\\n\\n", post["content"]) if p.strip()]
    return render_template("public/blog_post.html", post=post, paragraphs=paragraphs, related=related)


@main_bp.route("/search")
def search():
    """Navbar search across doctors, departments and blog posts."""
    q = request.args.get("q", "").strip()
    results = {"doctors": [], "departments": [], "posts": []}
    if len(q) >= 2:
        like = f"%{q}%"
        results["doctors"] = search_doctors({"q": q})
        results["departments"] = query_all(
            "SELECT * FROM departments WHERE name LIKE %s OR description LIKE %s", (like, like))
        results["posts"] = query_all(
            "SELECT * FROM blog_posts WHERE published=1 AND (title LIKE %s OR summary LIKE %s OR category LIKE %s)",
            (like, like, like))
    return render_template("public/search.html", q=q, results=results)


@main_bp.route("/contact", methods=["GET", "POST"])
def contact():
    # Typing /contact in the browser jumps to the contact section of the home page
    if request.method == "GET":
        return redirect(url_for("main.index") + "#contact")
    f = {k: request.form.get(k, "").strip() for k in ("name", "email", "subject", "message")}
    if len(f["name"]) < 2 or "@" not in f["email"] or len(f["message"]) < 10 or not f["subject"]:
        flash("Please fill in all contact fields (message at least 10 characters).", "danger")
    else:
        execute("INSERT INTO contact_messages (name, email, subject, message) VALUES (%s,%s,%s,%s)",
                (f["name"], f["email"], f["subject"][:150], f["message"][:3000]))
        for admin in query_all("SELECT id FROM users WHERE role='admin'"):
            notify(admin["id"], "New contact message", f"{f['name']}: {f['subject']}", "/admin/messages")
        flash("Thank you! Your message has been sent. We will reply within 24 hours.", "success")
    return redirect(url_for("main.index") + "#contact")


# ---------------------------------------------------------------- chatbot API
@main_bp.route("/api/chatbot", methods=["POST"])
def chatbot():
    """JSON in: {"message": "..."}  ->  JSON out: {"answer": html, "suggestions": [...]}"""
    data = request.get_json(silent=True) or {}
    return jsonify(chatbot_reply(str(data.get("message", ""))[:300]))


# ---------------------------------------------------------------- notifications
@main_bp.route("/notifications")
@login_required()
def notifications():
    rows = query_all("SELECT * FROM notifications WHERE user_id=%s ORDER BY id DESC LIMIT 100", (session["user_id"],))
    return render_template("notifications.html", notifications=rows)


@main_bp.route("/notifications/<int:notif_id>/open")
@login_required()
def open_notification(notif_id):
    n = query_one("SELECT * FROM notifications WHERE id=%s AND user_id=%s", (notif_id, session["user_id"]))
    if not n:
        abort(404)
    execute("UPDATE notifications SET is_read=1 WHERE id=%s", (notif_id,))
    return redirect(safe_next(n["link"]) or url_for("main.notifications"))


@main_bp.route("/notifications/read-all", methods=["POST"])
@login_required()
def read_all_notifications():
    execute("UPDATE notifications SET is_read=1 WHERE user_id=%s", (session["user_id"],))
    return redirect(safe_next(request.form.get("next")) or url_for("main.notifications"))
