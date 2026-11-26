"""
services/chatbot.py - Rule-based help chatbot (no external AI service).

How it works: the user's message is lower-cased and split into words; each
intent lists keywords; the intent with the most keyword hits wins. Some
answers are built from live database data (departments, doctors, fees).
Every reply also returns quick-reply suggestions shown as buttons.
"""
import re

from flask import current_app, url_for
from markupsafe import escape

from db import query_all

SUGGESTIONS = ["How do I book?", "Cancel appointment", "Video consultation",
               "Departments", "Consultation fees", "Emergency"]

# (intent name, keywords, answer) - answers may contain simple HTML links
INTENTS = [
    ("greet", {"hi", "hello", "hey", "namaste", "good"},
     "Hello! 👋 I'm the MediBook assistant. Ask me about booking, payments, video visits, departments or timings."),
    ("book", {"book", "booking", "appointment", "schedule", "slot", "consult", "see"},
     "To book: <b>1.</b> Open <a href='{doctors}'>Find Doctors</a> <b>2.</b> filter by department, fee, rating or date "
     "<b>3.</b> pick a free slot <b>4.</b> choose <i>In-clinic</i> or <i>Video</i> and confirm. "
     "You'll get an email/SMS confirmation and a downloadable PDF slip."),
    ("cancel", {"cancel", "cancellation", "refund", "refunded"},
     "Go to <a href='{appts}'>My Appointments</a> and click <b>Cancel</b> on any upcoming appointment. "
     "If you paid online, the fee is refunded automatically to the original payment method."),
    ("reschedule", {"reschedule", "change", "move", "postpone", "shift"},
     "Open <a href='{appts}'>My Appointments</a> and click <b>Reschedule</b>. Choose any free slot of the same doctor - "
     "your payment carries over."),
    ("video", {"video", "online", "telemedicine", "teleconsultation", "call", "virtual"},
     "Most doctors offer <b>video consultations</b>. Choose <i>Video</i> while booking and pay online; "
     "a secure meeting link appears in My Appointments and in your confirmation email."),
    ("payment", {"pay", "payment", "upi", "card", "razorpay", "online", "cash"},
     "You can pay online (UPI, cards, net banking via Razorpay) right after booking, or pay at the clinic "
     "for in-clinic visits. Video visits must be paid online."),
    ("timing", {"time", "timing", "timings", "open", "hours", "opd", "sunday", "working"},
     "OPD timings: <b>Monday-Saturday, 9:00 AM - 1:00 PM</b> (slots vary per doctor). "
     "Emergency services are open <b>24×7</b>."),
    ("emergency", {"emergency", "ambulance", "urgent", "accident", "critical", "bleeding", "chest"},
     "🚨 For a medical emergency call <b>{ambulance}</b> (ambulance) or our 24×7 emergency desk "
     "<b>{emergency}</b> immediately. Do not wait for an online appointment."),
    ("prescription", {"prescription", "medicine", "medicines", "report", "pdf", "slip", "download"},
     "After your visit, the doctor's digital prescription appears in <a href='{appts}'>My Appointments</a> - "
     "you can view it or download it as PDF. Appointment slips are downloadable too."),
    ("location", {"where", "address", "location", "map", "direction", "directions", "reach"},
     "We are at <b>{address}</b>. See the map in the <a href='{contact}'>Contact</a> section."),
    ("contact", {"contact", "phone", "number", "email", "helpline", "support"},
     "Call us at <b>{phone}</b> or email <b>{email}</b>. You can also use the <a href='{contact}'>contact form</a>."),
    ("account", {"register", "signup", "account", "otp", "verify", "verification", "password", "forgot", "login"},
     "Register with your email - we send a 6-digit OTP to verify it. You can log in with your password or with an "
     "email OTP, and reset a forgotten password from the login page."),
    ("review", {"review", "rating", "rate", "feedback", "testimonial"},
     "After a completed visit, open My Appointments and click <b>Rate</b> to leave a 1-5 star review."),
    ("thanks", {"thanks", "thank", "ok", "okay", "great", "bye"},
     "You're welcome! Take care and stay healthy. 💙"),
]


def _links():
    c = current_app.config
    return dict(doctors=url_for("main.doctors"), appts=url_for("patient.appointments"),
                contact=url_for("main.index") + "#contact", phone=c["HOSPITAL_PHONE"],
                email=c["HOSPITAL_EMAIL"], address=c["HOSPITAL_ADDRESS"],
                emergency=c["EMERGENCY_PHONE"], ambulance=c["AMBULANCE_PHONE"])


def reply(message):
    text = (message or "").lower().strip()
    words = set(re.findall(r"[a-z]+", text))
    if not words:
        return {"answer": "Please type a question. 🙂", "suggestions": SUGGESTIONS}

    # ---- Data-driven answers ------------------------------------------------
    departments = query_all("SELECT id, name FROM departments ORDER BY name")
    for dep in departments:   # "cardiology doctor", "who is the dermatologist"
        key = dep["name"].lower().split()[0]
        # whole-word match on a 6-letter stem ("cardio" -> cardiologist);
        # short names like "ENT" must match exactly (not inside "appointment")
        if any(w.startswith(key[:6]) if len(key) > 3 else w == key for w in words):
            docs = query_all(
                """SELECT d.id, u.name, d.consultation_fee FROM doctors d JOIN users u ON u.id=d.user_id
                   WHERE d.department_id=%s AND u.is_active=1 ORDER BY u.name""", (dep["id"],))
            if docs:
                # names come from the DB, so escape them before building HTML
                items = "".join(f"<li><a href='{url_for('main.doctor_profile', doctor_id=d['id'])}'>{escape(d['name'])}</a>"
                                f" - ₹{d['consultation_fee']:.0f}</li>" for d in docs)
                return {"answer": f"Our <b>{escape(dep['name'])}</b> specialists:<ul class='mb-0'>{items}</ul>",
                        "suggestions": ["How do I book?", "Video consultation"]}
    if words & {"department", "departments", "speciality", "specialities", "specialty", "services"}:
        names = ", ".join(str(escape(d["name"])) for d in departments)
        return {"answer": f"We have {len(departments)} departments: <b>{names}</b>. "
                          "Ask e.g. <i>“cardiology doctors”</i> to see the specialists.",
                "suggestions": ["Cardiology doctors", "Pediatrics doctors", "Consultation fees"]}
    if words & {"fee", "fees", "cost", "price", "charge", "charges", "expensive", "cheap"}:
        row = query_all("SELECT MIN(consultation_fee) lo, MAX(consultation_fee) hi FROM doctors")[0]
        return {"answer": f"Consultation fees range from <b>₹{row['lo']:.0f}</b> to <b>₹{row['hi']:.0f}</b> "
                          f"depending on the specialist. Filter by fee on <a href='{url_for('main.doctors')}'>Find Doctors</a>.",
                "suggestions": ["How do I book?", "Payment options"]}

    # ---- Keyword intents ------------------------------------------------------
    best, best_score = None, 0
    for name, keywords, answer in INTENTS:
        score = len(words & keywords)
        if score > best_score:
            best, best_score = answer, score
    if best:
        return {"answer": best.format(**_links()), "suggestions": SUGGESTIONS}
    return {"answer": "Sorry, I didn't get that. 🤔 Try one of the topics below, or call us at "
                      f"<b>{current_app.config['HOSPITAL_PHONE']}</b>.",
            "suggestions": SUGGESTIONS}
