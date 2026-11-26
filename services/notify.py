"""
services/notify.py - Email, SMS and in-app notifications.

* Email uses SMTP (smtplib) when MAIL_SERVER/MAIL_USERNAME/MAIL_PASSWORD are set.
* SMS uses the Twilio REST API when TWILIO_* keys are set.
* Without credentials (DEMO MODE) messages are not sent; they are stored in
  the message_log table with status 'logged' so the examiner can see exactly
  what would have been sent (Admin -> Messages -> Email/SMS log).

Sending never crashes a page: failures are caught and logged as 'failed'.
"""
import smtplib
from email.message import EmailMessage

import requests
from flask import current_app

from db import execute


def _log(channel, recipient, subject, body, status):
    try:
        execute(
            "INSERT INTO message_log (channel, recipient, subject, body, status) VALUES (%s,%s,%s,%s,%s)",
            (channel, recipient, subject, body, status),
        )
    except Exception:          # logging must never break the caller
        current_app.logger.exception("message_log insert failed")


def email_enabled():
    c = current_app.config
    return bool(c["MAIL_SERVER"] and c["MAIL_USERNAME"] and c["MAIL_PASSWORD"])


def send_email(to, subject, body):
    """Send a plain-text email (or log it in demo mode). Returns True if sent."""
    if not to:
        return False
    if not email_enabled():
        _log("email", to, subject, body, "logged")
        return False
    c = current_app.config
    msg = EmailMessage()
    msg["From"] = f"{c['HOSPITAL_NAME']} <{c['MAIL_SENDER']}>"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(c["MAIL_SERVER"], c["MAIL_PORT"], timeout=15) as smtp:
            smtp.starttls()
            smtp.login(c["MAIL_USERNAME"], c["MAIL_PASSWORD"])
            smtp.send_message(msg)
        _log("email", to, subject, body, "sent")
        return True
    except Exception as exc:
        current_app.logger.warning("Email failed: %s", exc)
        _log("email", to, subject, body, "failed")
        return False


def sms_enabled():
    c = current_app.config
    return bool(c["TWILIO_SID"] and c["TWILIO_TOKEN"] and c["TWILIO_FROM"])


def send_sms(phone, body):
    """Send an SMS via Twilio (or log it in demo mode). Indian 10-digit numbers get +91."""
    if not phone:
        return False
    to = phone if phone.startswith("+") else "+91" + phone
    if not sms_enabled():
        _log("sms", to, None, body, "logged")
        return False
    c = current_app.config
    try:
        r = requests.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{c['TWILIO_SID']}/Messages.json",
            data={"To": to, "From": c["TWILIO_FROM"], "Body": body},
            auth=(c["TWILIO_SID"], c["TWILIO_TOKEN"]), timeout=15,
        )
        r.raise_for_status()
        _log("sms", to, None, body, "sent")
        return True
    except Exception as exc:
        current_app.logger.warning("SMS failed: %s", exc)
        _log("sms", to, None, body, "failed")
        return False


def notify(user_id, title, message, link=None):
    """Create an in-app notification (navbar bell)."""
    execute(
        "INSERT INTO notifications (user_id, title, message, link) VALUES (%s,%s,%s,%s)",
        (user_id, title[:120], message[:255], link),
    )


def notify_all_channels(user, title, message, link=None, sms=True):
    """In-app + email (+ SMS) to one user dict with id/name/email/phone keys."""
    notify(user["id"], title, message, link)
    hospital = current_app.config["HOSPITAL_NAME"]
    send_email(user["email"], f"{title} - {hospital}",
               f"Dear {user['name']},\n\n{message}\n\nRegards,\n{hospital}")
    if sms:
        send_sms(user.get("phone"), f"{hospital}: {message}")
