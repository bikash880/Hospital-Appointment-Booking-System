"""
app.py - Application entry point (application factory pattern).

    python app.py            -> http://127.0.0.1:5000

Blueprints (one per area):
    routes/main.py     public website, doctor search, blog, contact, chatbot API, notifications
    routes/auth.py     register + OTP verification, login (password or OTP), reset password
    routes/patient.py  profile, medical history, book / cancel / reschedule, reviews, PDFs
    routes/payment.py  Razorpay test-mode checkout or built-in demo gateway
    routes/doctor.py   slots, leave days, appointments, prescriptions, patient history, earnings
    routes/admin.py    dashboard charts, doctors, departments, patients, payments, reviews,
                       announcements, blog, messages, reports (Excel / PDF)
"""
import os

from flask import Flask, render_template, session
from markupsafe import Markup
from flask_wtf.csrf import CSRFError, generate_csrf

from config import Config
from db import close_db, query_all, query_value
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.doctor import doctor_bp
from routes.main import main_bp
from routes.patient import patient_bp
from routes.payment import payment_bp
from services.helpers import format_date, format_time, money, stars
from services.reminders import send_due_reminders, start_scheduler
from services.security import csrf


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    csrf.init_app(app)                      # CSRF protection for every POST
    app.teardown_appcontext(close_db)       # close DB connection after each request

    # ---- Jinja filters & globals -------------------------------------------
    app.jinja_env.filters.update(hm=format_time, d=format_date, inr=money, stars=stars)
    app.jinja_env.globals["csrf_field"] = lambda: Markup(
        f'<input type="hidden" name="csrf_token" value="{generate_csrf()}">')

    @app.context_processor
    def inject_globals():
        """Values available in every template: hospital info + notification bell."""
        data = {"cfg": app.config, "unread_count": 0, "recent_notifications": []}
        if "user_id" in session:
            try:
                data["unread_count"] = query_value(
                    "SELECT COUNT(*) FROM notifications WHERE user_id=%s AND is_read=0", (session["user_id"],))
                data["recent_notifications"] = query_all(
                    "SELECT * FROM notifications WHERE user_id=%s ORDER BY id DESC LIMIT 6", (session["user_id"],))
            except Exception:
                pass   # never break page rendering because of the bell
        return data

    # ---- Blueprints ----------------------------------------------------------
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(patient_bp, url_prefix="/patient")
    app.register_blueprint(payment_bp, url_prefix="/payment")
    app.register_blueprint(doctor_bp, url_prefix="/doctor")
    app.register_blueprint(admin_bp, url_prefix="/admin")

    # ---- Error pages ---------------------------------------------------------
    @app.errorhandler(404)
    def not_found(e):
        return render_template("error.html", code=404, message="The page you are looking for does not exist."), 404

    @app.errorhandler(413)
    def too_large(e):
        return render_template("error.html", code=413, message="File too large. Maximum upload size is 2 MB."), 413

    @app.errorhandler(CSRFError)
    def csrf_error(e):
        return render_template("error.html", code=400,
                               message="Your form expired or was tampered with. Please go back, refresh and try again."), 400

    @app.errorhandler(500)
    def server_error(e):
        return render_template("error.html", code=500,
                               message="Something went wrong on our side. Check that MySQL is running."), 500

    # ---- CLI:  flask --app app send-reminders ---------------------------------
    @app.cli.command("send-reminders")
    def send_reminders_cmd():
        print(f"Sent {send_due_reminders(app)} reminder(s).")

    return app


app = create_app()

if __name__ == "__main__":
    # FLASK_DEBUG=0 for a demo without auto-reload / debugger
    debug = os.environ.get("FLASK_DEBUG", "1") == "1"
    # The debug reloader runs two processes; start the reminder thread only in
    # the one that actually serves requests (WERKZEUG_RUN_MAIN=true).
    if app.config["ENABLE_SCHEDULER"] and (not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true"):
        start_scheduler(app)
    app.run(debug=debug, port=int(os.environ.get("PORT", "5000")))
