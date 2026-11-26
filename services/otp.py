"""
services/otp.py - One-time passwords (6 digits) for email verification,
passwordless login and password reset.

Security:
  * codes come from the `secrets` module (cryptographically random)
  * only a salted hash of the code is stored
  * codes expire (OTP_EXPIRY_MINUTES) and allow OTP_MAX_ATTEMPTS guesses
  * a new code cannot be requested more often than OTP_RESEND_SECONDS
"""
import secrets
from datetime import datetime, timedelta

from flask import current_app
from werkzeug.security import check_password_hash, generate_password_hash

from db import execute, query_one
from services.notify import send_email

PURPOSE_TEXT = {
    "verify": "verify your email address",
    "login": "log in",
    "reset": "reset your password",
}


def seconds_until_resend(email, purpose):
    """0 if a new OTP may be sent now, else seconds to wait."""
    last = query_one(
        "SELECT created_at FROM otp_codes WHERE email=%s AND purpose=%s ORDER BY id DESC LIMIT 1",
        (email, purpose),
    )
    if not last:
        return 0
    wait = current_app.config["OTP_RESEND_SECONDS"] - (datetime.now() - last["created_at"]).total_seconds()
    return max(0, int(wait))


def issue_otp(email, purpose):
    """Create, store and email a new OTP.
    Returns (code, sent): the plain code (for demo display) and whether the email really went out."""
    code = f"{secrets.randbelow(1_000_000):06d}"
    minutes = current_app.config["OTP_EXPIRY_MINUTES"]
    # Invalidate older unused codes for the same purpose
    execute("UPDATE otp_codes SET used=1 WHERE email=%s AND purpose=%s AND used=0", (email, purpose))
    execute(
        "INSERT INTO otp_codes (email, purpose, code_hash, expires_at) VALUES (%s,%s,%s,%s)",
        (email, purpose, generate_password_hash(code), datetime.now() + timedelta(minutes=minutes)),
    )
    hospital = current_app.config["HOSPITAL_NAME"]
    sent = send_email(
        email, f"Your {hospital} verification code: {code}",
        f"Your one-time code to {PURPOSE_TEXT[purpose]} is:\n\n    {code}\n\n"
        f"It expires in {minutes} minutes. If you did not request this, ignore this email.",
    )
    return code, sent


def check_otp(email, purpose, code):
    """Validate a code. Returns (ok: bool, message: str)."""
    row = query_one(
        "SELECT * FROM otp_codes WHERE email=%s AND purpose=%s AND used=0 ORDER BY id DESC LIMIT 1",
        (email, purpose),
    )
    if not row:
        return False, "No active code. Please request a new one."
    if row["expires_at"] < datetime.now():
        return False, "This code has expired. Please request a new one."
    if row["attempts"] >= current_app.config["OTP_MAX_ATTEMPTS"]:
        return False, "Too many wrong attempts. Please request a new code."
    if not check_password_hash(row["code_hash"], (code or "").strip()):
        execute("UPDATE otp_codes SET attempts = attempts + 1 WHERE id=%s", (row["id"],))
        return False, "Incorrect code. Please try again."
    execute("UPDATE otp_codes SET used=1 WHERE id=%s", (row["id"],))
    return True, "Verified."
