"""
tests/e2e_test.py - Automated end-to-end test (90 checks) of every feature over real HTTP,
with real CSRF tokens, against the running app and the real MySQL database.

How to run (from the project folder, with MySQL running):
    mysql -u root -p < database/schema.sql     # fresh sample data (the test changes data)
    python app.py                               # terminal 1
    python tests/e2e_test.py                    # terminal 2
Expected last line:  90/90 passed
Reset the database again afterwards to remove the test records.
"""
import re, threading, time, datetime as dt, html
import requests, mysql.connector

BASE = "http://127.0.0.1:5000"
db = mysql.connector.connect(host="127.0.0.1", user="root", database="hospital_db", autocommit=True)
def q(sql, *p):
    c = db.cursor(dictionary=True); c.execute(sql, p); r = c.fetchall(); c.close(); return r
def v(sql, *p):
    r = q(sql, *p); return list(r[0].values())[0] if r else None

results = []
def check(name, cond, info=""):
    results.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  -> {info}"))

for _ in range(40):
    try: requests.get(BASE, timeout=1); break
    except Exception: time.sleep(0.5)

class S(requests.Session):
    """Session that auto-fills the CSRF token from the last page."""
    token = ""
    def get(self, url, **kw):
        r = super().get(BASE + url, **kw)
        m = re.search(r'name="csrf-token" content="([^"]+)"', r.text)
        if m: self.token = m.group(1)
        return r
    def post(self, url, data=None, csrf=True, **kw):
        if not self.token: self.get("/")
        data = dict(data or {})
        if csrf: data["csrf_token"] = self.token
        r = super().post(BASE + url, data=data, **kw)
        m = re.search(r'name="csrf-token" content="([^"]+)"', r.text)
        if m: self.token = m.group(1)
        return r

def login(email, pw):
    s = S(); s.get("/login"); r = s.post("/login", {"email": email, "password": pw}); return s, r
def demo_code(text):
    m = re.search(r"your code is (\d{6})", text); return m.group(1) if m else None
def txt(r): return html.unescape(r.text)

def free_for(doctor_id, patient_id=12, extra=""):
    """A free future slot of this doctor that does not clash with the patient's bookings."""
    return q(f"""SELECT * FROM time_slots s WHERE s.doctor_id=%s AND s.is_booked=0 AND s.slot_date > CURDATE() {extra}
                 AND NOT EXISTS (SELECT 1 FROM appointments a JOIN time_slots t ON t.id=a.slot_id
                   WHERE a.patient_id=%s AND a.status='booked' AND t.slot_date=s.slot_date AND t.start_time=s.start_time)
                 ORDER BY s.slot_date, s.start_time LIMIT 1""", doctor_id, patient_id)[0]

# ================= PUBLIC =================
r = requests.get(BASE + "/")
check("Home has all sections", all(s in r.text for s in ['id="about"', 'id="departments"', 'id="doctors"', 'id="testimonials"', 'id="faq"', 'id="contact"', 'maps.google.com', 'data-toggle-theme', 'emergencyModal', 'chatbox']))
r = requests.get(BASE + "/doctors", params={"department": 1})
check("Filter by department", "Arjun Mehta" in r.text and "Priya Sharma" not in r.text)
r = requests.get(BASE + "/doctors", params={"max_fee": 500})
check("Filter by max fee", "Sameer Khan" in r.text and "Vikram Singh" not in r.text)
r = requests.get(BASE + "/doctors", params={"min_rating": 4.4})
avg = q("""SELECT u.name, COALESCE(AVG(rv.rating), 0) a FROM doctors d JOIN users u ON u.id=d.user_id
           LEFT JOIN reviews rv ON rv.doctor_id=d.id AND rv.is_approved=1 WHERE u.is_active=1 GROUP BY d.id, u.name""")
check("Filter by min rating (matches live averages)", all((x["name"] in r.text) == (float(x["a"]) >= 4.4) for x in avg)
      and any(float(x["a"]) >= 4.4 for x in avg), [(x["name"], float(x["a"])) for x in avg])
r = requests.get(BASE + "/doctors", params={"visit": "video"})
check("Filter video-only", "Rohan Das" not in r.text and "Arjun Mehta" in r.text)
r = requests.get(BASE + "/doctors", params={"availability": "week", "sort": "fee_low"})
check("Availability + sort", r.text.find("Sameer Khan") < r.text.find("Vikram Singh") and r.text.find("Sameer Khan") > 0)
r = requests.get(BASE + "/search", params={"q": "migraine"})
check("Global search finds blog", "Managing Migraine" in r.text)
r = requests.get(BASE + "/avatar/doctor/2.svg")
check("Generated doctor avatar SVG", r.headers["Content-Type"].startswith("image/svg") and "<svg" in r.text)

# ================= CSRF / chatbot =================
r = requests.post(BASE + "/login", data={"email": "x", "password": "y"})
check("CSRF: POST without token rejected (400)", r.status_code == 400)
s = S(); s.get("/")
def bot(msg):
    return s.post("/api/chatbot", csrf=False, headers={"X-CSRFToken": s.token}, json={"message": msg}).json()
check("Chatbot: booking help", "Find Doctors" in bot("how do i book an appointment")["answer"])
check("Chatbot: department doctors from DB", "Arjun Mehta" in bot("cardiology doctors")["answer"])
check("Chatbot: fees from DB", "₹300" in bot("what are the fees")["answer"])
check("Chatbot: emergency", "108" in bot("it's an emergency")["answer"])
check("Chatbot: 'appointment' not mistaken for ENT", "ENT" not in bot("cancel my appointment")["answer"])
check("Chatbot: fallback + suggestions", len(bot("qwerty zzz")["suggestions"]) > 0)

# ================= REGISTER + OTP =================
s = S(); s.get("/register")
reg = dict(name="Anita Test", email="anita.test@example.com", phone="9876543210", gender="female",
           password="weak", confirm="weak", terms="on")
r = s.post("/register", reg)
check("Weak password rejected", "at least 8 characters" in txt(r))
reg.update(password="secure123", confirm="secure123")
r = s.post("/register", reg)
code = demo_code(r.text)
check("Register -> OTP page (demo code shown)", code and "Verify your email" in r.text)
check("OTP stored hashed", v("SELECT code_hash FROM otp_codes WHERE email=%s ORDER BY id DESC LIMIT 1", reg["email"]).startswith(("pbkdf2", "scrypt")))
r = s.post("/verify", {"code": "000000" if code != "000000" else "111111"})
check("Wrong OTP rejected", "Incorrect code" in txt(r))
r = s.post("/resend/verify")
check("Resend cool-down enforced", "Please wait" in txt(r))
r = s.post("/verify", {"code": code})
check("Correct OTP verifies + logs in", "Email verified" in txt(r) and v("SELECT email_verified FROM users WHERE email=%s", reg["email"]) == 1)
check("Verification email logged (demo)", v("SELECT COUNT(*) FROM message_log WHERE recipient=%s AND channel='email'", reg["email"]) >= 1)
pb = s
r = s.post("/register", dict(reg, email="ravi@example.com"))  # logged-in user posting again still validated
_, r = login("anita.test@example.com", "wrong999")
check("Wrong password rejected", "Invalid email or password" in txt(r))

# OTP login
s2 = S(); s2.get("/login/otp"); r = s2.post("/login/otp", {"email": "ravi@example.com"})
r = s2.post("/login/otp", {"code": demo_code(r.text)})
check("Passwordless OTP login", "Welcome, Ravi Kumar" in txt(r))
# forgot / reset
s3 = S(); s3.get("/forgot"); r = s3.post("/forgot", {"email": "john@example.com"})
c3 = demo_code(r.text)
r = s3.post("/reset", {"code": c3, "password": "newpass123", "confirm": "newpass123"})
_, r2 = login("john@example.com", "newpass123")
check("Password reset with OTP", "Password changed" in txt(r) and "Welcome, John Mathew" in txt(r2))

# ================= PATIENT BOOKING =================
pa, r = login("ravi@example.com", "patient123")
check("Patient login", "Hello, Ravi" in txt(r))
slot = free_for(1)
pa.get(f"/patient/book/{slot['id']}")
r = pa.post(f"/patient/book/{slot['id']}", {"visit_type": "video", "pay_mode": "clinic", "reason": "chest pain"})
appt = q("SELECT * FROM appointments WHERE slot_id=%s AND status='booked'", slot["id"])[0]
check("Video booking forced to online payment", "/payment/" in r.url and appt["visit_type"] == "video" and appt["video_link"].startswith("https://meet.jit.si/"))
r = pa.get("/patient/appointments")
check("Video link hidden until paid", appt["video_link"] not in r.text)
r = pa.post(f"/payment/{appt['id']}/demo", {"method": "card", "card_number": "4000 0000 0000 0002"})
check("Demo payment failure path", "Payment failed" in txt(r) and v("SELECT payment_status FROM appointments WHERE id=%s", appt["id"]) == "unpaid")
r = pa.post(f"/payment/{appt['id']}/demo", {"method": "upi", "upi_id": "success@razorpay"})
check("Demo payment success", "Payment successful" in r.text and v("SELECT payment_status FROM appointments WHERE id=%s", appt["id"]) == "paid")
r = pa.post(f"/payment/{appt['id']}/demo", {"method": "upi", "upi_id": "success@razorpay"})
check("No double charge on re-submit", v("SELECT COUNT(*) FROM payments WHERE appointment_id=%s AND status='paid'", appt["id"]) == 1)
r = pa.get("/patient/appointments")
check("Video link visible after payment", appt["video_link"] in r.text)
r = pa.get(f"/patient/appointments/{appt['id']}/slip.pdf")
check("PDF slip download", r.headers["Content-Type"] == "application/pdf" and r.content[:4] == b"%PDF")
check("Booking + payment notifications", v("SELECT COUNT(*) FROM notifications WHERE user_id=12 AND title IN ('Appointment booked','Payment received')") >= 2
      and v("SELECT COUNT(*) FROM message_log WHERE channel='sms' AND body LIKE %s", "%booked%") >= 1)

# clinic booking, pay at clinic
slot2 = free_for(8, extra="AND s.slot_date > CURDATE() + INTERVAL 1 DAY")
pa.get(f"/patient/book/{slot2['id']}")
r = pa.post(f"/patient/book/{slot2['id']}", {"visit_type": "clinic", "pay_mode": "clinic"})
a2 = q("SELECT * FROM appointments WHERE slot_id=%s AND status='booked'", slot2["id"])[0]
check("Clinic booking, pay at clinic", "Pay at the clinic" in txt(r) and a2["payment_status"] == "unpaid")
# patient clash: same time, another doctor
clash = q("SELECT id FROM time_slots WHERE doctor_id=2 AND slot_date=%s AND start_time=%s AND is_booked=0", slot["slot_date"], slot["start_time"])
if clash:
    pa.get(f"/patient/book/{clash[0]['id']}")
    r = pa.post(f"/patient/book/{clash[0]['id']}", {"visit_type": "clinic", "pay_mode": "clinic"})
    check("Patient double-booking at same time blocked", "another appointment at this time" in txt(r))

# concurrency: two patients, same slot, same instant (5 rounds)
wins, logs = 0, []
for row in q("SELECT id FROM time_slots WHERE doctor_id=5 AND is_booked=0 AND slot_date > CURDATE() ORDER BY slot_date DESC LIMIT 5"):
    pa.get(f"/patient/book/{row['id']}"); pb.get(f"/patient/book/{row['id']}")
    out, bar = [], threading.Barrier(2)
    def go(sess, sid=row["id"]):
        data = {"visit_type": "clinic", "pay_mode": "clinic", "reason": "race", "csrf_token": sess.token}
        bar.wait(); rr = requests.Session.post(sess, BASE + f"/patient/book/{sid}", data=data)
        alerts = re.findall(r'role="alert">\s*<i[^>]*></i>\s*(.*?)\s*<button', html.unescape(rr.text), re.S)
        out.append(any("Appointment booked" in a for a in alerts))   # alerts only, not the notification bell
        logs.append(re.findall(r'role="alert">\s*<i[^>]*></i>\s*(.*?)\s*<button', html.unescape(rr.text), re.S))
    ts = [threading.Thread(target=go, args=(x,)) for x in (pa, pb)]
    [t.start() for t in ts]; [t.join() for t in ts]
    n = v("SELECT COUNT(*) FROM appointments WHERE slot_id=%s AND status<>'cancelled'", row["id"])
    wins += sorted(out) == [False, True] and n == 1
check(f"Concurrent double booking blocked ({wins}/5 rounds exactly one winner)", wins == 5, logs)

# reschedule
new_slot = free_for(1, extra=f"AND s.id<>{slot['id']} AND s.slot_date >= CURDATE() + INTERVAL 3 DAY")
pa.get(f"/patient/appointments/{appt['id']}/reschedule")
r = pa.post(f"/patient/appointments/{appt['id']}/reschedule", {"slot_id": new_slot["id"]})
check("Reschedule moves slot + frees old one",
      v("SELECT slot_id FROM appointments WHERE id=%s", appt["id"]) == new_slot["id"]
      and v("SELECT is_booked FROM time_slots WHERE id=%s", slot["id"]) == 0
      and v("SELECT is_booked FROM time_slots WHERE id=%s", new_slot["id"]) == 1, txt(r)[:300])
# cancel with refund
r = pa.post(f"/patient/appointments/{appt['id']}/cancel")
check("Cancel paid appt -> refunded + slot freed",
      v("SELECT payment_status FROM appointments WHERE id=%s", appt["id"]) == "refunded"
      and v("SELECT status FROM payments WHERE appointment_id=%s AND gateway_payment_id LIKE 'pay_DEMO%%' ORDER BY id DESC LIMIT 1", appt["id"]) == "refunded"
      and v("SELECT is_booked FROM time_slots WHERE id=%s", new_slot["id"]) == 0)
# ownership
other = v("SELECT a.id FROM appointments a WHERE a.patient_id<>12 AND a.status='booked' LIMIT 1")
r = pa.post(f"/patient/appointments/{other}/cancel")
check("Cannot cancel another patient's appointment", v("SELECT status FROM appointments WHERE id=%s", other) == "booked")
check("Cannot open another patient's slip", pa.get(f"/patient/appointments/{other}/slip.pdf").status_code == 404)

# review
done = v("SELECT a.id FROM appointments a WHERE a.patient_id=12 AND a.status='completed' AND NOT EXISTS (SELECT 1 FROM reviews r WHERE r.appointment_id=a.id) LIMIT 1")
pa.get(f"/patient/appointments/{done}/review")
r = pa.post(f"/patient/appointments/{done}/review", {"rating": 5, "comment": "Excellent care!"})
check("Rate & review completed visit", v("SELECT rating FROM reviews WHERE appointment_id=%s", done) == 5)
r = pa.post(f"/patient/appointments/{a2['id']}/review", {"rating": 5})
check("Cannot review a non-completed visit", v("SELECT COUNT(*) FROM reviews WHERE appointment_id=%s", a2["id"]) == 0)
# profile + history
pa.get("/patient/profile")
r = pa.post("/patient/history", {"entry_type": "allergy", "title": "Peanuts", "notes": "Severe"})
check("Add medical history", v("SELECT COUNT(*) FROM medical_history WHERE patient_id=12 AND title='Peanuts'") == 1)
r = pa.post("/patient/profile", {"name": "Ravi Kumar", "phone": "9123456780", "blood_group": "B+", "gender": "male", "dob": "1990-04-12"})
check("Update profile", "Profile updated" in txt(r))
r = pa.get("/admin/dashboard")
check("Role isolation (patient -> admin)", "not authorised" in txt(r))

# ================= DOCTOR =================
doc, r = login("arjun@hospital.com", "doctor123")
check("Doctor login", "Good day, Dr. Arjun" in txt(r))
start = dt.date.today() + dt.timedelta(days=30)
leave_day = start + dt.timedelta(days=1)
doc.get("/doctor/leaves")
r = doc.post("/doctor/leaves", {"leave_date": leave_day.isoformat(), "reason": "Workshop"})
check("Add leave day", "Leave added" in txt(r))
doc.get("/doctor/slots")
r = doc.post("/doctor/slots", {"slot_date": start.isoformat(), "days": 3, "start_time": "14:00", "end_time": "16:00", "duration": "30"})
created = v("SELECT COUNT(*) FROM time_slots WHERE doctor_id=1 AND slot_date BETWEEN %s AND %s", start, start + dt.timedelta(days=2))
on_leave = v("SELECT COUNT(*) FROM time_slots WHERE doctor_id=1 AND slot_date=%s", leave_day)
sundays = sum(1 for i in range(3) if (start + dt.timedelta(days=i)).weekday() == 6 and start + dt.timedelta(days=i) != leave_day)
check("Multi-day slot generation skips leave day (+Sundays)", on_leave == 0 and created == 4 * (2 - sundays), (created, sundays, txt(r)[:200]))
r = doc.post("/doctor/slots", {"slot_date": start.isoformat(), "days": 1, "start_time": "14:00", "end_time": "17:00", "duration": "30"})
check("Overlapping slots skipped", start.weekday() == 6 or "2 slot(s) created, 4 skipped" in txt(r))
booked_day = v("SELECT s.slot_date FROM appointments a JOIN time_slots s ON s.id=a.slot_id WHERE a.doctor_id=1 AND a.status='booked' AND s.slot_date > CURDATE() LIMIT 1")
r = doc.post("/doctor/leaves", {"leave_date": booked_day.isoformat()})
check("Leave blocked on day with bookings", "booked appointment" in txt(r))
target = v("SELECT a.id FROM appointments a WHERE a.doctor_id=1 AND a.status='booked' LIMIT 1")
doc.get(f"/doctor/appointments/{target}/prescription")
r = doc.post(f"/doctor/appointments/{target}/prescription", {
    "diagnosis": "Viral fever", "advice": "Rest", "follow_up_date": "",
    "medicine[]": ["Paracetamol", "ORS", ""], "dosage[]": ["650 mg", "1 sachet", ""], "frequency[]": ["1-0-1", "1-1-1", ""],
    "duration[]": ["5 days", "2 days", ""], "instructions[]": ["After food", "", ""]})
check("Digital prescription saved + visit completed",
      v("SELECT COUNT(*) FROM prescription_items pi JOIN prescriptions p ON p.id=pi.prescription_id WHERE p.appointment_id=%s", target) == 2
      and v("SELECT status FROM appointments WHERE id=%s", target) == "completed")
pid_t = v("SELECT patient_id FROM appointments WHERE id=%s", target)
check("Patient notified of prescription", v("SELECT COUNT(*) FROM notifications WHERE user_id=%s AND title='Prescription ready'", pid_t) >= 1)
r = doc.get(f"/patient/prescription/{target}.pdf")
check("Prescription PDF (doctor)", r.content[:4] == b"%PDF")
not_mine = v("SELECT a.id FROM appointments a JOIN prescriptions p ON p.appointment_id=a.id WHERE a.doctor_id<>1 LIMIT 1")
check("Doctor cannot view another doctor's prescription", doc.get(f"/patient/prescription/{not_mine}").status_code == 404)
stranger = v("SELECT id FROM users WHERE role='patient' AND id NOT IN (SELECT patient_id FROM appointments WHERE doctor_id=1) LIMIT 1")
check("Doctor cannot view unrelated patient history", stranger is None or doc.get(f"/doctor/patients/{stranger}").status_code == 404)
r = doc.get("/doctor/earnings")
check("Earnings page with chart", 'data-chart="bar"' in r.text and "chart.js@4.4.1" in r.text)

# ================= ADMIN =================
adm, r = login("admin@hospital.com", "admin123")
r = adm.get("/admin/dashboard")
check("Admin dashboard charts", r.text.count("data-chart=") == 3)
adm.get("/admin/departments")
r = adm.post("/admin/departments", {"name": "Ophthalmology", "description": "Eye care", "icon": "eye"})
check("Add department", "Ophthalmology" in txt(r))
r = adm.post("/admin/departments/1/delete")
check("Cannot delete department with doctors", "Cannot delete" in txt(r))
adm.get("/admin/doctors/add")
dep = v("SELECT id FROM departments WHERE name='Ophthalmology'")
r = adm.post("/admin/doctors/add", {"name": "Dr. Isha Menon", "email": "isha@hospital.com", "phone": "9876500099", "password": "isha12345",
             "department_id": dep, "specialization": "Eye Surgeon", "qualification": "MBBS, MS", "experience_years": 7,
             "consultation_fee": 650, "languages": "English", "video_consult": "on"})
_, r2 = login("isha@hospital.com", "isha12345")
check("Add doctor (can log in)", "Isha Menon" in txt(r) and "Good day, Dr. Isha" in txt(r2))
before = v("SELECT COUNT(*) FROM users")
r = adm.post("/admin/doctors/add", {"name": "Dup Doc", "email": "arjun@hospital.com", "phone": "9876500098", "password": "dup123456",
             "department_id": dep, "specialization": "X"})
check("Duplicate doctor email rejected atomically", "already registered" in txt(r) and v("SELECT COUNT(*) FROM users") == before)
isha = v("SELECT d.id FROM doctors d JOIN users u ON u.id=d.user_id WHERE u.email='isha@hospital.com'")
adm.post(f"/admin/doctors/{isha}/toggle")
_, r = login("isha@hospital.com", "isha12345")
check("Deactivated doctor blocked + hidden", "deactivated" in txt(r) and "Isha" not in requests.get(BASE + "/doctors").text)
pay = q("SELECT id, appointment_id FROM payments WHERE status='paid' ORDER BY id DESC LIMIT 1")[0]
adm.get("/admin/payments")
adm.post(f"/admin/payments/{pay['id']}/refund")
check("Admin refund", v("SELECT status FROM payments WHERE id=%s", pay["id"]) == "refunded")
rev = q("SELECT id, doctor_id FROM reviews WHERE is_approved=1 AND rating=5 LIMIT 1")[0]
before_cnt = v("SELECT COUNT(*) FROM reviews WHERE doctor_id=%s AND is_approved=1", rev["doctor_id"])
adm.post(f"/admin/reviews/{rev['id']}/toggle")
check("Hide review (moderation)", v("SELECT COUNT(*) FROM reviews WHERE doctor_id=%s AND is_approved=1", rev["doctor_id"]) == before_cnt - 1)
adm.get("/admin/announcements")
adm.post("/admin/announcements", {"title": "Holiday notice", "body": "OPD closed on Friday.", "audience": "patient"})
check("Announcement notifies patients only",
      v("SELECT COUNT(*) FROM notifications WHERE title LIKE '%%Holiday notice'") == v("SELECT COUNT(*) FROM users WHERE role='patient' AND is_active=1"))
adm.get("/admin/blog/new")
adm.post("/admin/blog/new", {"title": "Staying Hydrated in Summer", "category": "Wellness", "summary": "Why water matters more than you think.",
         "content": "Water regulates body temperature.\n\nDrink 2-3 litres a day, more if you exercise outdoors and sweat a lot.", "icon": "droplet-half", "published": "on"})
check("Blog post published", "Staying Hydrated" in requests.get(BASE + "/blog/staying-hydrated-in-summer").text)
s = S(); s.get("/")
s.post("/contact", {"name": "Kiran", "email": "kiran@example.com", "subject": "Parking", "message": "Is there parking for visitors?"})
check("Contact form -> admin notified", v("SELECT COUNT(*) FROM notifications WHERE user_id=1 AND title='New contact message'") >= 1)
r = adm.get("/admin/reports/export.xlsx")
check("Excel export", r.content[:2] == b"PK")
r = adm.get("/admin/reports/export.pdf")
check("PDF report export", r.content[:4] == b"%PDF")

# ================= SECURITY =================
_, r = login("' OR '1'='1", "x")
check("SQL injection login fails", "Invalid email" in txt(r))
requests.get(BASE + "/search", params={"q": "'; DROP TABLE users;--"})
check("SQL injection search harmless", v("SELECT COUNT(*) FROM users") > 0)
check("All passwords hashed", all(x["h"].startswith(("pbkdf2:", "scrypt:")) for x in q("SELECT password_hash h FROM users")))
s = S(); s.get("/login?next=https://evil.example.com/steal")
r = s.post("/login", {"email": "ravi@example.com", "password": "patient123"}, allow_redirects=False)
check("Open redirect blocked (next=https://evil...)", r.status_code == 302 and "evil" not in r.headers.get("Location", ""), r.headers.get("Location"))
s = S(); s.get("/login?next=/patient/profile")
r = s.post("/login", {"email": "ravi@example.com", "password": "patient123"}, allow_redirects=False)
check("Safe 'next' redirect honoured", r.headers.get("Location", "").endswith("/patient/profile"), r.headers.get("Location"))
# reminders: an appointment starting within 24 h gets exactly one reminder
import subprocess, sys, os
out = subprocess.run([sys.executable, "-m", "flask", "--app", "app", "send-reminders"], capture_output=True, text=True,
                     cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
out2 = subprocess.run([sys.executable, "-m", "flask", "--app", "app", "send-reminders"], capture_output=True, text=True,
                      cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
check("Reminders sent once (24 h window, no duplicates)", "Sent 0 reminder" in out2.stdout
      and v("SELECT COUNT(*) FROM message_log WHERE body LIKE 'Reminder:%%' OR body LIKE '%%: Reminder:%%'") >= 1, (out.stdout, out2.stdout))
check("DB: no slot has two active appointments",
      q("SELECT slot_id FROM appointments WHERE status<>'cancelled' GROUP BY slot_id HAVING COUNT(*)>1") == [])

# ================= EXTRA CASES (TC-11, 19, 39, 41, 55, 68, 81, 82) =================
r = requests.get(BASE + "/blog", params={"category": "Cardiology"})
check("TC-11 Blog category filter", "10 Habits for a Healthy Heart" in r.text and "Managing Migraine" not in r.text)
booked = q("SELECT s.id, s.doctor_id FROM time_slots s WHERE s.is_booked=1 AND s.slot_date > CURDATE() + INTERVAL 1 DAY LIMIT 1")[0]
r = requests.get(BASE + f"/doctors/{booked['doctor_id']}")
check("TC-39 Booked slot not offered on profile", f"/patient/book/{booked['id']}\"" not in r.text)
pz, _ = login("pooja@example.com", "patient123")
past = q("SELECT id FROM time_slots WHERE slot_date < CURDATE() AND is_booked=0 LIMIT 1")[0]["id"]
pz.get("/doctors")
r = pz.post(f"/patient/book/{past}", {"visit_type": "clinic", "pay_mode": "clinic"})
check("TC-41 Past slot cannot be booked", v("SELECT COUNT(*) FROM appointments WHERE slot_id=%s AND status='booked'", past) == 0)
doc2, _ = login("neha@hospital.com", "doctor123")
doc2.get("/doctor/slots")
r = doc2.post("/doctor/slots", {"slot_date": (dt.date.today() + dt.timedelta(days=40)).isoformat(), "days": 1,
                                "start_time": "12:00", "end_time": "10:00", "duration": "30"})
check("TC-55 Invalid slot range rejected", "End time must be after start time" in txt(r))
s4 = S(); s4.get("/login/otp"); r = s4.post("/login/otp", {"email": "fatima@example.com"})
good = demo_code(r.text)
for _ in range(5):
    s4.post("/login/otp", {"code": "000000" if good != "000000" else "111111"})
r = s4.post("/login/otp", {"code": good})
check("TC-19 OTP locked after 5 wrong attempts (even the right code)", "Too many wrong attempts" in txt(r))
adm2, _ = login("admin@hospital.com", "admin123")
adm2.get("/admin/patients")
adm2.post("/admin/patients/17/toggle")
_, r = login("pooja@example.com", "patient123")
check("TC-68 Blocked patient cannot log in", "deactivated" in txt(r))
adm2.post("/admin/patients/17/toggle")
done2 = v("""SELECT a.id FROM appointments a WHERE a.patient_id=13 AND a.status='completed'
             AND NOT EXISTS (SELECT 1 FROM reviews r WHERE r.appointment_id=a.id) LIMIT 1""")
an, _ = login("anita@example.com", "patient123")
an.get(f"/patient/appointments/{done2}/review")
an.post(f"/patient/appointments/{done2}/review", {"rating": 4, "comment": "<script>alert(1)</script>"})
d2 = v("SELECT doctor_id FROM appointments WHERE id=%s", done2)
r = requests.get(BASE + f"/doctors/{d2}")
check("TC-81 XSS payload rendered as text", "<script>alert(1)</script>" not in r.text and "&lt;script&gt;alert(1)&lt;/script&gt;" in r.text)
an.get("/patient/profile")
r = an.post("/patient/profile", {"name": "Anita Rao", "phone": "9123456781"},
            files={"photo": ("shell.php", b"<?php system($_GET[1]); ?>", "application/x-php")})
check("TC-82a Non-image upload rejected", "must be a PNG, JPG or WEBP" in txt(r) and v("SELECT photo FROM users WHERE id=13") is None)
r = an.post("/patient/profile", {"name": "Anita Rao", "phone": "9123456781"},
            files={"photo": ("big.png", b"0" * (3 * 1024 * 1024), "image/png")})
check("TC-82b Oversized upload rejected (413)", r.status_code == 413)
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478"
                    "9c63000100000500010d0a2db40000000049454e44ae426082")
an.get("/patient/profile")
r = an.post("/patient/profile", {"name": "Anita Rao", "phone": "9123456781"}, files={"photo": ("me.png", PNG, "image/png")})
ph = v("SELECT photo FROM users WHERE id=13")
check("TC-82c Valid image saved under a server-generated name", bool(ph) and ph.startswith("patient13_") and ph.endswith(".png"), ph)

# ================= REGRESSION: double submits & favicon =================
dz, _ = login("suresh@example.com", "patient123")
slot9 = free_for(9, patient_id=14, extra="AND s.slot_date > CURDATE() + INTERVAL 2 DAY")
dz.get(f"/patient/book/{slot9['id']}")
tok = dz.token
dz.post(f"/patient/book/{slot9['id']}", {"visit_type": "clinic", "pay_mode": "online"})
dz.token = tok   # replay the same form (what a double-click sends)
r = dz.post(f"/patient/book/{slot9['id']}", {"visit_type": "clinic", "pay_mode": "online"})
check("Double-click Confirm: told 'already booked', not 'someone else'", "You have already booked this slot" in txt(r)
      and v("SELECT COUNT(*) FROM appointments WHERE slot_id=%s AND status='booked'", slot9["id"]) == 1, txt(r)[:200])
a9 = v("SELECT id FROM appointments WHERE slot_id=%s AND status='booked'", slot9["id"])
dz.get(f"/payment/{a9}")
tok = dz.token
dz.post(f"/payment/{a9}/demo", {"method": "upi", "upi_id": "success@razorpay"})
dz.token = tok
r = dz.post(f"/payment/{a9}/demo", {"method": "upi", "upi_id": "success@razorpay"})
check("Double-click Pay: receipt shown (no 404), charged once", r.status_code == 200 and "Payment successful" in r.text
      and v("SELECT COUNT(*) FROM payments WHERE appointment_id=%s AND status='paid'", a9) == 1, r.status_code)
r = requests.get(BASE + "/favicon.ico")
check("favicon.ico served", r.status_code == 200 and "svg" in r.headers["Content-Type"])

print(f"\n{sum(results)}/{len(results)} passed")
