"""
config.py - Central configuration. Every value can be overridden with an
environment variable or a line in a local `.env` file (copy `.env.example`
to `.env`), so no secrets live in the code. `.env` is git-ignored.

Optional integrations switch on automatically when their keys are set:
    Email (SMTP)  -> MAIL_SERVER, MAIL_USERNAME, MAIL_PASSWORD
    SMS (Twilio)  -> TWILIO_SID, TWILIO_TOKEN, TWILIO_FROM
    Payments      -> RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET  (use TEST keys)
Without them the app runs in DEMO MODE: emails/SMS are written to the
message_log table (Admin -> Messages) and payments use a built-in test gateway.
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_env_file(path=os.path.join(BASE_DIR, ".env")):
    """Read KEY=VALUE lines from .env (if present). Real environment variables win."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()


def _bool(name, default=False):
    return os.environ.get(name, str(default)).lower() in ("1", "true", "yes", "on")


class Config:
    # ---------------- Flask ----------------
    SECRET_KEY = os.environ.get("SECRET_KEY", "sepm-medibook-dev-secret-change-me")
    SESSION_COOKIE_HTTPONLY = True          # JS cannot read the session cookie
    SESSION_COOKIE_SAMESITE = "Lax"         # basic CSRF defence in depth
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024    # 2 MB upload limit (photos)
    WTF_CSRF_TIME_LIMIT = None              # CSRF token valid for the whole session

    # ---------------- MySQL ----------------
    # 127.0.0.1 rather than "localhost": on Windows "localhost" tries IPv6 first,
    # adding ~2 s to every connection when MySQL listens on IPv4 only.
    MYSQL_HOST = os.environ.get("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = int(os.environ.get("MYSQL_PORT", "3306"))
    MYSQL_USER = os.environ.get("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
    MYSQL_DB = os.environ.get("MYSQL_DB", "hospital_db")

    # ---------------- Hospital details (shown on the website) ----------------
    HOSPITAL_NAME = os.environ.get("HOSPITAL_NAME", "MediBook Hospital")
    HOSPITAL_PHONE = os.environ.get("HOSPITAL_PHONE", "+91 40 2345 6789")
    EMERGENCY_PHONE = os.environ.get("EMERGENCY_PHONE", "+91 40 2345 0000")
    AMBULANCE_PHONE = os.environ.get("AMBULANCE_PHONE", "108")
    HOSPITAL_EMAIL = os.environ.get("HOSPITAL_EMAIL", "care@medibook.example")
    HOSPITAL_ADDRESS = os.environ.get("HOSPITAL_ADDRESS", "Road No. 1, Banjara Hills, Hyderabad, Telangana 500034")
    MAP_QUERY = os.environ.get("MAP_QUERY", "Banjara Hills, Hyderabad")   # Google Maps embed search text

    # ---------------- Email (SMTP) - e.g. Gmail with an App Password ----------
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "")          # smtp.gmail.com
    MAIL_PORT = int(os.environ.get("MAIL_PORT", "587"))
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_SENDER = os.environ.get("MAIL_SENDER", "") or MAIL_USERNAME

    # ---------------- SMS (Twilio) ----------------
    TWILIO_SID = os.environ.get("TWILIO_SID", "")
    TWILIO_TOKEN = os.environ.get("TWILIO_TOKEN", "")
    TWILIO_FROM = os.environ.get("TWILIO_FROM", "")

    # ---------------- Payments (Razorpay TEST mode) ----------------
    RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "")
    RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "")

    # ---------------- Behaviour ----------------
    OTP_EXPIRY_MINUTES = 10
    OTP_MAX_ATTEMPTS = 5
    OTP_RESEND_SECONDS = 60
    # In demo mode (no SMTP configured) the OTP is also shown on screen so the
    # app can be demonstrated without an email account. Never enable in production.
    SHOW_OTP_ON_SCREEN = _bool("SHOW_OTP_ON_SCREEN", True)
    REMINDER_HOURS_BEFORE = 24
    REMINDER_CHECK_MINUTES = 5
    ENABLE_SCHEDULER = _bool("ENABLE_SCHEDULER", True)     # background reminder thread
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
