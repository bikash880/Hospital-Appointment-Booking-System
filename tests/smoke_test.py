"""
tests/smoke_test.py - Opens every page as public user, patient, doctor and admin using
Flask's test client (no server needed, MySQL must be running). Expected: FAILURES: 0

Run from the project folder:   python tests/smoke_test.py .
"""
import os, sys, re
ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
os.chdir(ROOT); sys.path.insert(0, ROOT)
import app as appmod
import mysql.connector

app = appmod.app
app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, PROPAGATE_EXCEPTIONS=True)
db = mysql.connector.connect(host="127.0.0.1", user="root", database="hospital_db", autocommit=True)
def one(sql):
    c = db.cursor(); c.execute(sql); r = c.fetchone(); c.close(); return r[0]

appt_completed = one("SELECT a.id FROM appointments a JOIN prescriptions p ON p.appointment_id=a.id WHERE a.patient_id=12 LIMIT 1")
appt_upcoming = one("SELECT a.id FROM appointments a JOIN time_slots s ON s.id=a.slot_id WHERE a.patient_id=12 AND a.status='booked' AND s.slot_date>CURDATE() LIMIT 1")
appt_doc1 = one("SELECT a.id FROM appointments a WHERE a.doctor_id=1 AND a.status<>'cancelled' LIMIT 1")
free_slot = one("SELECT id FROM time_slots WHERE is_booked=0 AND slot_date>CURDATE() LIMIT 1")
patient_of_doc1 = one("SELECT patient_id FROM appointments WHERE doctor_id=1 LIMIT 1")
post_id = one("SELECT id FROM blog_posts LIMIT 1")
slug = one("SELECT slug FROM blog_posts LIMIT 1")

pages = {
    None: ["/", "/departments", "/doctors", "/doctors?q=card&department=1&max_fee=900&min_rating=3&availability=week&visit=video&sort=fee_low",
           "/doctors?availability=today", "/doctors/1", "/avatar/doctor/3.svg", "/blog", "/blog?category=Cardiology", f"/blog/{slug}",
           "/search?q=heart", "/search?q=x", "/login", "/register", "/login/otp", "/forgot", "/nope-404"],
    ("ravi@example.com", "patient"): ["/patient/dashboard", "/patient/profile", "/patient/appointments", "/patient/appointments?tab=past",
           f"/patient/book/{free_slot}", f"/patient/appointments/{appt_upcoming}/reschedule", f"/patient/appointments/{appt_upcoming}/slip.pdf",
           f"/patient/prescription/{appt_completed}", f"/patient/prescription/{appt_completed}.pdf",
           f"/patient/appointments/{appt_completed}/review", "/notifications", "/admin/dashboard"],
    ("arjun@hospital.com", "doctor"): ["/doctor/dashboard", "/doctor/slots", "/doctor/leaves", "/doctor/appointments",
           "/doctor/appointments?status=completed&visit=video", f"/doctor/appointments/{appt_doc1}/prescription", "/doctor/patients",
           f"/doctor/patients/{patient_of_doc1}", "/doctor/earnings", "/doctor/profile", "/notifications"],
    ("admin@hospital.com", "admin"): ["/admin/dashboard", "/admin/doctors", "/admin/doctors/add", "/admin/doctors/1/edit", "/admin/departments",
           "/admin/patients", "/admin/patients/12", "/admin/appointments", "/admin/appointments?status=booked&visit=video&payment=paid&q=a",
           "/admin/payments", "/admin/payments?status=paid&method=demo", "/admin/reviews", "/admin/reviews?show=low", "/admin/announcements",
           "/admin/blog", "/admin/blog/new", f"/admin/blog/{post_id}/edit", "/admin/messages", "/admin/reports",
           "/admin/reports/export.pdf", "/admin/reports/export.xlsx", f"/patient/prescription/{appt_completed}"],
}
fails = 0
for who, urls in pages.items():
    c = app.test_client()
    if who:
        email, role = who
        pw = {"patient": "patient123", "doctor": "doctor123", "admin": "admin123"}[role]
        r = c.post("/login", data={"email": email, "password": pw})
        assert r.status_code == 302, (email, r.status_code)
    for u in urls:
        try:
            r = c.get(u)
            ok = r.status_code in (200, 302) or (u == "/nope-404" and r.status_code == 404)
            extra = r.mimetype
        except Exception as e:
            ok, r, extra = False, None, f"{type(e).__name__}: {e}"
        fails += not ok
        print(("OK  " if ok else "FAIL"), r.status_code if r else "EXC", who[1] if who else "public", u, "" if ok else extra)
print("FAILURES:", fails)
