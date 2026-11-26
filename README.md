# MediBook: Hospital Appointment Booking System (v2)

MediBook is a full hospital website with online appointment booking. It was built for the Software Engineering & Project Management (SEPM) course using **HTML, CSS, JavaScript, Bootstrap 5, Python Flask and MySQL**.

> This is an academic project. "MediBook Hospital" is fictional, and all sample people and emails use `example.com`.

---

## 1. Features

### Public website
- Responsive blue/white medical theme with a **dark-mode toggle** (it remembers your choice) and scroll animations.
- Home page sections: navbar with search, hero banner, stats counters, About Us, Departments, **Our Doctors** (cards with photos and ratings), Testimonials carousel, Health Blog, FAQ, Contact form with a **Google Map**, and footer.
- **Emergency button**: a pulsing red button opens one-tap call links for the ambulance and the emergency desk.
- **Chatbot (MediBot)**: rule-based answers for booking, fees, departments, video visits and timings. Some answers come live from the database.
- Global **search** across doctors, departments and blog posts.
- **Health blog** with categories.

### Patient
- Registration with **email OTP verification**, login with a password **or** an email OTP, and forgot/reset password by OTP.
- **Profile** with photo, blood group, date of birth and emergency contact.
- **Medical history**: conditions, allergies, surgeries and medications.
- **Search and filter doctors** by name or specialty, department, maximum fee, minimum rating, availability (today, the next 7 days or a specific date) and video visits. Results can be sorted.
- **Book** an appointment as an **in-clinic** or **online video** visit (video uses a Jitsi Meet link, so no app install is needed).
- **Cancel** an appointment (a paid fee is refunded automatically) or **reschedule** it to another slot.
- **Online payment**: Razorpay in test mode, or the built-in demo test gateway.
- **PDF appointment slip** and **PDF prescription** downloads.
- **Rate and review** doctors after a completed visit.
- **Email and SMS** confirmations, plus automatic **reminders 24 hours before** each appointment.
- **Notifications** panel (the bell icon).

### Doctor
- Dashboard with **today's appointments**, the next patient, latest reviews and announcements.
- **Time slots**: generate slots for one or more days (for example 9–1 in 30-minute slots for 5 days). Past times, overlapping slots and leave days are skipped.
- **Leave days**: marking a day as leave removes that day's free slots and blocks new ones.
- **Digital prescriptions**: diagnosis, any number of medicines, advice and a follow-up date.
- **Patient history**: profile, medical history and all past visits with diagnoses.
- **Earnings summary**: monthly chart, payment methods and transactions.

### Admin
- Dashboard **charts**: appointments per day, monthly revenue and top doctors.
- Manage **doctors** (with photo upload; doctors can be deactivated), **departments**, **patients** (block/unblock), **payments** (with refunds), **reviews** (hide/delete), **announcements**, **blog posts** and **contact messages**.
- An **email/SMS log** that shows every message the system sent, or would have sent in demo mode.
- **Reports** for any date range, exported to **Excel (.xlsx)** or **PDF**.

### Security and integrity
- **Double booking is impossible.** The system takes a row lock (`SELECT … FOR UPDATE`) and makes a conditional update, and the database has a `UNIQUE` index on the active slot as a final guard. An automated test sends two bookings at the same instant: exactly one succeeds.
- Passwords are stored as salted hashes. OTPs are hashed, expire after 10 minutes, allow 5 attempts and have a 60-second resend cool-down.
- **Role-based access** on every route, plus ownership checks (a patient can only see their own data).
- **CSRF protection** on every form (Flask-WTF), parameterised SQL (prevents SQL injection), HttpOnly/SameSite session cookies, open-redirect protection and safe file uploads.

---

## 2. Folder structure

```
Hospital Appointment Booking System/
├── app.py                 # App factory: blueprints, CSRF, template filters, error pages, CLI, reminder thread
├── config.py              # All settings (DB, hospital info, email/SMS/Razorpay keys) from .env / env vars
├── .env.example           # Copy to .env and fill in your own values (.env is never committed)
├── db.py                  # MySQL connection per request + query helpers
├── requirements.txt
├── database/
│   └── schema.sql         # 17 tables + constraints + rich sample data (relative to today's date)
├── routes/                # One Flask Blueprint per module
│   ├── main.py            # public site, doctor search, blog, contact, search, chatbot API, notifications
│   ├── auth.py            # register + OTP, login (password/OTP), forgot/reset, logout
│   ├── patient.py         # profile, history, book, cancel, reschedule, slip PDF, prescription, review
│   ├── payment.py         # Razorpay test checkout / demo gateway, signature verification
│   ├── doctor.py          # slots, leaves, appointments, prescriptions, patient history, earnings
│   └── admin.py           # dashboard, CRUD screens, refunds, moderation, reports + exports
├── services/              # Business logic reused by routes
│   ├── security.py        # @login_required(roles), CSRF, safe redirects
│   ├── doctors.py         # doctor search / rating / availability queries
│   ├── notify.py          # email (SMTP), SMS (Twilio), in-app notifications, message log
│   ├── otp.py             # issue / verify one-time codes
│   ├── payments.py        # Razorpay orders, HMAC verification, refunds
│   ├── pdfs.py            # ReportLab: slip, prescription, report
│   ├── excel.py           # openpyxl report workbook
│   ├── chatbot.py         # rule-based chatbot
│   ├── reminders.py       # 24 h reminder job (thread + CLI)
│   ├── avatar.py          # generated SVG doctor portraits
│   └── helpers.py         # formatting, uploads, slugs, video links
├── templates/             # Jinja2 + Bootstrap 5 (50 templates)
│   ├── base.html          # navbar, dark mode, notifications, footer, chatbot, emergency modal
│   ├── _macros.html       # badges, star ratings, doctor card, stat tile, chart card
│   ├── layouts/dashboard.html   # role-based sidebar layout
│   ├── public/  auth/  patient/  payment/  doctor/  admin/
│   └── notifications.html, error.html
├── static/
│   ├── css/style.css      # theme, dark mode, animations, widgets
│   ├── js/main.js         # dark mode, animations, chatbot, form helpers
│   ├── js/charts.js       # Chart.js setup (accessible, dark-mode aware)
│   ├── img/hero.svg       # hero illustration
│   └── uploads/           # uploaded profile photos
├── tests/
│   ├── smoke_test.py      # opens all 62 pages for every role
│   └── e2e_test.py        # 90 automated functional checks over HTTP
└── docs/                  # SEPM documentation
    ├── 01_SRS.md
    ├── 02_Diagrams.md     # use case, class, ER, sequence, activity, DFD
    ├── 03_Project_Management.md   # Gantt chart, COCOMO, risk analysis
    └── 04_Test_Cases.md
```

---

## 3. Steps to run (Windows)

### Prerequisites
- **Python 3.10 or newer**
- **MySQL 8**: MySQL Server or **XAMPP** (MariaDB 10.3+) both work
- An internet connection in the browser, because Bootstrap, the icons, Google Fonts, Chart.js and the Google Map load from CDNs

### Step 1: Create the database with sample data
```powershell
mysql -u root -p < database/schema.sql
```
In MySQL Workbench or phpMyAdmin you can instead open `database/schema.sql` and run or import the whole file.
⚠ The script **drops and recreates** `hospital_db`. Re-running it resets everything to fresh sample data, which is handy before a demo.

### Step 2: Install the Python packages
```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### Step 3: Create your `.env` file
```powershell
copy .env.example .env
```
Open `.env` and set at least `SECRET_KEY`, plus `MYSQL_PASSWORD` if your MySQL root user has one.
`.env` is listed in `.gitignore`, so your passwords and keys are never pushed to GitHub.

### Step 4: Run
```powershell
python app.py
```
Then open **http://127.0.0.1:5000**.

### Demo logins
| Role | Email | Password |
|---|---|---|
| Admin | admin@hospital.com | admin123 |
| Doctor | arjun@hospital.com (also neha, priya, rahul, kavya, ananya, vikram, sameer, meera, rohan @hospital.com) | doctor123 |
| Patient | ravi@example.com (also anita, suresh, fatima, john, pooja @example.com) | patient123 |

### Demo mode: no accounts or API keys needed
| Feature | Without configuration | To enable it for real |
|---|---|---|
| Email OTP and notifications | The OTP is **shown on screen**, and every email is stored in **Admin → Messages → Email/SMS log** | Set the `MAIL_*` variables below |
| SMS | Stored in the same log | Set the `TWILIO_*` variables |
| Payments | Built-in **test gateway**. Success: card `4111 1111 1111 1111` or UPI `success@razorpay`. Failure: card `4000 0000 0000 0002` | Set the Razorpay **test** keys |
| Video visits | Jitsi Meet links work as they are (free, no key) | – |
| Map | Google Maps embed works as it is (no key) | Change `MAP_QUERY` |

### Optional: real email, SMS and Razorpay (test mode)
Fill in these lines in your `.env` file:
```ini
# Gmail: Google Account -> Security -> 2-Step Verification -> App passwords
MAIL_SERVER=smtp.gmail.com
MAIL_USERNAME=yourname@gmail.com
MAIL_PASSWORD=your-16-char-app-password
SHOW_OTP_ON_SCREEN=0

# Twilio trial: console.twilio.com
TWILIO_SID=ACxxxxxxxx
TWILIO_TOKEN=xxxxxxxx
TWILIO_FROM=+1xxxxxxxxxx

# Razorpay: dashboard.razorpay.com -> Test Mode -> API Keys
RAZORPAY_KEY_ID=rzp_test_xxxxxxxx
RAZORPAY_KEY_SECRET=xxxxxxxx
```
Restart `python app.py` after editing `.env`.

### Reminders
A background thread checks every 5 minutes and reminds patients 24 hours before their appointment. To run the check once by hand:
```powershell
flask --app app send-reminders
```

### Running the automated tests
```powershell
python tests/smoke_test.py                 # every page, every role (MySQL must be running)
python app.py                              # in one terminal ...
python tests/e2e_test.py                   # ... 90 checks in another; expects "90/90 passed"
mysql -u root -p < database/schema.sql     # reset the data afterwards
```

### This PC's MySQL (installed earlier with winget)
MySQL 8.4 keeps its data in `C:\Users\bikas\mysql` (user `root`, no password, local connections only). It is not a Windows service, so after a reboot start it in its own terminal and leave that window open:
```powershell
& "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqld.exe" --defaults-file="C:\Users\bikas\mysql\my.ini" --console
```

---

## 4. Troubleshooting
| Problem | Fix |
|---|---|
| `Access denied for user 'root'` | Set `MYSQL_PASSWORD` in the same terminal you run `python app.py` from |
| `Can't connect to MySQL server` | Start MySQL (XAMPP Control Panel, or the command above) |
| `Unknown database 'hospital_db'` | Run `database/schema.sql` |
| No free slots or old dates | Re-run `schema.sql`. Sample slots are generated relative to the day you run it |
| "Your form expired" (400) | Refresh the page. The CSRF token belongs to your session |
| `ModuleNotFoundError` | Run `venv\Scripts\activate`, then `pip install -r requirements.txt` |
| Port 5000 busy | Set `PORT=5001` in `.env`, then `python app.py` |

The basic v1 of this project (three roles, no payments or OTP) is saved as `Hospital Appointment Booking System - v1 backup.zip` in the Downloads folder.
