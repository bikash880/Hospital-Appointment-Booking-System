"""
routes/auth.py - Authentication:
    /register          patient sign-up -> email OTP verification
    /verify            enter the 6-digit code (+ resend)
    /login             email + password (all roles)
    /login/otp         passwordless login with an emailed code
    /forgot, /reset    reset a forgotten password with an emailed code
    /logout

Doctors are created by the admin; the admin account comes from schema.sql.
"""
import re

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import execute, query_one
from services.notify import email_enabled, notify
from services.otp import check_otp, issue_otp, seconds_until_resend
from services.security import dashboard_url, safe_next

auth_bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$")
PHONE_RE = re.compile(r"^[6-9]\d{9}$")          # Indian mobile numbers


def password_problems(pw):
    """Password policy: 8+ characters with at least one letter and one digit."""
    if len(pw) < 8:
        return "Password must be at least 8 characters."
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "Password must contain both letters and numbers."
    return None


def send_code(email, purpose):
    """Issue an OTP, respecting the resend cool-down. In demo mode (no SMTP
    configured) the code is also flashed on screen so the app can be demoed."""
    wait = seconds_until_resend(email, purpose)
    if wait:
        flash(f"Please wait {wait} seconds before requesting another code.", "warning")
        return False
    code, sent = issue_otp(email, purpose)
    if not email_enabled() and current_app.config["SHOW_OTP_ON_SCREEN"]:
        flash(f"DEMO MODE (email not configured): your code is {code}", "info")
    elif sent:
        flash(f"We sent a 6-digit code to {email}.", "info")
    else:
        # SMTP configured but failed (server down, wrong password...): be honest with the user
        flash("We couldn't send the verification email right now. Please use 'Resend code' in a minute, "
              f"or call {current_app.config['HOSPITAL_PHONE']}.", "warning")
        return False
    return True


def start_session(user):
    """Log the user in. session.clear() first prevents session fixation."""
    nxt = session.get("next")
    flashes = session.get("_flashes", [])     # keep messages flashed just before login
    session.clear()
    if flashes:
        session["_flashes"] = flashes
    session.permanent = False
    session.update(user_id=user["id"], name=user["name"], role=user["role"])
    if user["role"] == "doctor":
        doc = query_one("SELECT id FROM doctors WHERE user_id=%s", (user["id"],))
        session["doctor_id"] = doc["id"] if doc else None
    flash(f"Welcome, {user['name']}!", "success")
    return redirect(safe_next(nxt) or dashboard_url(user["role"]))


# ------------------------------------------------------------------ register
@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = {k: request.form.get(k, "").strip() for k in ("name", "email", "phone", "gender")}
        f["email"] = f["email"].lower()
        password, confirm = request.form.get("password", ""), request.form.get("confirm", "")

        errors = []
        if len(f["name"]) < 3:
            errors.append("Name must be at least 3 characters.")
        if not EMAIL_RE.match(f["email"]):
            errors.append("Enter a valid email address.")
        if not PHONE_RE.match(f["phone"]):
            errors.append("Enter a valid 10-digit mobile number.")
        if problem := password_problems(password):
            errors.append(problem)
        if password != confirm:
            errors.append("Passwords do not match.")
        if not request.form.get("terms"):
            errors.append("Please accept the terms and privacy policy.")
        if not errors and query_one("SELECT id FROM users WHERE email=%s", (f["email"],)):
            errors.append("An account with this email already exists. Try logging in.")
        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("auth/register.html", form=f)

        execute(
            "INSERT INTO users (name, email, phone, gender, password_hash, role, email_verified) "
            "VALUES (%s,%s,%s,%s,%s,'patient',0)",
            (f["name"], f["email"], f["phone"], f["gender"] or None, generate_password_hash(password)),
        )
        session["pending_email"] = f["email"]
        send_code(f["email"], "verify")
        return redirect(url_for("auth.verify"))
    return render_template("auth/register.html", form={})


@auth_bp.route("/verify", methods=["GET", "POST"])
def verify():
    """Email verification with OTP (after registration or first login)."""
    email = session.get("pending_email")
    if not email:
        return redirect(url_for("auth.login"))
    if request.method == "POST":
        ok, msg = check_otp(email, "verify", request.form.get("code"))
        if not ok:
            flash(msg, "danger")
        else:
            execute("UPDATE users SET email_verified=1 WHERE email=%s", (email,))
            user = query_one("SELECT * FROM users WHERE email=%s", (email,))
            notify(user["id"], "Welcome to MediBook",
                   "Your email is verified. Find a doctor and book your first appointment.", "/doctors")
            flash("Email verified successfully!", "success")
            return start_session(user)
    return render_template("auth/verify.html", email=email, purpose="verify",
                           resend_url=url_for("auth.resend", purpose="verify"))


@auth_bp.route("/resend/<purpose>", methods=["POST"])
def resend(purpose):
    key = {"verify": "pending_email", "login": "otp_email", "reset": "reset_email"}.get(purpose)
    email = session.get(key) if key else None
    if email:
        send_code(email, purpose)
    target = {"verify": "auth.verify", "login": "auth.login_otp", "reset": "auth.reset"}.get(purpose, "auth.login")
    return redirect(url_for(target))


# ------------------------------------------------------------------ login
@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.args.get("next"):
        session["next"] = request.args["next"]
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = query_one("SELECT * FROM users WHERE email=%s", (email,))
        # Same message for unknown email and wrong password (no account enumeration)
        if not user or not check_password_hash(user["password_hash"], request.form.get("password", "")):
            flash("Invalid email or password.", "danger")
        elif not user["is_active"]:
            flash("Your account has been deactivated. Please contact the hospital.", "danger")
        elif not user["email_verified"]:
            session["pending_email"] = email
            send_code(email, "verify")
            flash("Please verify your email to continue.", "warning")
            return redirect(url_for("auth.verify"))
        else:
            return start_session(user)
        return render_template("auth/login.html", email=email)
    return render_template("auth/login.html", email="")


@auth_bp.route("/login/otp", methods=["GET", "POST"])
def login_otp():
    """Step 1: ask for email and send a code. Step 2: verify the code."""
    if request.method == "POST" and "email" in request.form:
        email = request.form.get("email", "").strip().lower()
        user = query_one("SELECT id, is_active FROM users WHERE email=%s", (email,))
        session["otp_email"] = email
        if user and user["is_active"]:
            send_code(email, "login")
        else:   # do not reveal whether the account exists
            flash(f"If an account exists for {email}, a code has been sent.", "info")
        return redirect(url_for("auth.login_otp"))

    email = session.get("otp_email")
    if request.method == "POST" and email:
        ok, msg = check_otp(email, "login", request.form.get("code"))
        if not ok:
            flash(msg, "danger")
        else:
            user = query_one("SELECT * FROM users WHERE email=%s AND is_active=1", (email,))
            if user:
                execute("UPDATE users SET email_verified=1 WHERE id=%s", (user["id"],))  # code proves ownership
                return start_session(user)
    if email:
        return render_template("auth/verify.html", email=email, purpose="login",
                               resend_url=url_for("auth.resend", purpose="login"))
    return render_template("auth/login_otp.html")


# ------------------------------------------------------------------ password reset
@auth_bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        session["reset_email"] = email
        if query_one("SELECT id FROM users WHERE email=%s AND is_active=1", (email,)):
            send_code(email, "reset")
        else:
            flash(f"If an account exists for {email}, a code has been sent.", "info")
        return redirect(url_for("auth.reset"))
    return render_template("auth/forgot.html")


@auth_bp.route("/reset", methods=["GET", "POST"])
def reset():
    email = session.get("reset_email")
    if not email:
        return redirect(url_for("auth.forgot"))
    if request.method == "POST":
        password = request.form.get("password", "")
        problem = password_problems(password)
        if problem:
            flash(problem, "danger")
        elif password != request.form.get("confirm", ""):
            flash("Passwords do not match.", "danger")
        else:
            ok, msg = check_otp(email, "reset", request.form.get("code"))
            if not ok:
                flash(msg, "danger")
            else:
                execute("UPDATE users SET password_hash=%s, email_verified=1 WHERE email=%s",
                        (generate_password_hash(password), email))
                session.pop("reset_email", None)
                flash("Password changed. Please log in with your new password.", "success")
                return redirect(url_for("auth.login"))
    return render_template("auth/reset.html", email=email)


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))
