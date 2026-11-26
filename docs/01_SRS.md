# Software Requirements Specification (SRS)
## MediBook: Hospital Appointment Booking System
*Follows IEEE Std 830-1998 · Version 2.0 · November 2026*

---

## 1. Introduction

### 1.1 Purpose
This document specifies the functional and non-functional requirements of **MediBook**, a web-based hospital website and appointment booking system. It is written for the project team, the faculty evaluator and future maintainers. It is the baseline for design, implementation and testing.

### 1.2 Scope
MediBook is the public website of a multi-specialty hospital together with three role-based portals:

- **Patients** discover doctors, book in-clinic or video consultations, pay online, receive reminders, download slips and prescriptions, and review doctors.
- **Doctors** manage their availability, see appointments, write digital prescriptions and track earnings.
- **Administrators** manage master data, moderate content, process refunds and generate reports.

The system **guarantees that one time slot can never be held by two active appointments**.

**Out of scope:** in-hospital billing, inventory, laboratory and pharmacy modules, insurance claims, native mobile apps, and real-time video infrastructure (video uses external Jitsi Meet rooms).

### 1.3 Definitions and acronyms
| Term | Meaning |
|---|---|
| Slot | A doctor's bookable interval (date, start time, end time) |
| Active appointment | An appointment with status *booked* or *completed* |
| Double booking | Two active appointments on the same slot |
| OTP | One-time password: a 6-digit code sent by email |
| Demo mode | Running without SMTP, SMS or Razorpay keys. Messages are logged and payments use a test gateway |
| RBAC | Role-based access control |
| CSRF | Cross-site request forgery |
| HMAC | Hash-based message authentication code (used to verify Razorpay signatures) |

### 1.4 References
1. IEEE Std 830-1998, *Recommended Practice for Software Requirements Specifications*
2. Flask 3.x, Flask-WTF, ReportLab and openpyxl documentation
3. MySQL 8.0 Reference Manual (InnoDB locking, generated columns)
4. Razorpay Payments documentation (Orders API, payment signature verification)
5. Bootstrap 5.3 and Chart.js 4 documentation

### 1.5 Overview
Section 2 describes the product in general terms. Section 3 lists the specific requirements. Diagrams are in `02_Diagrams.md`, planning and estimation in `03_Project_Management.md`, and test cases in `04_Test_Cases.md`.

---

## 2. Overall description

### 2.1 Product perspective
MediBook is a new, self-contained three-tier web application that integrates with optional external services:

```
Browser (HTML/CSS/JS, Bootstrap 5, Chart.js)
        │ HTTPS
Flask application (Python) ── services: OTP, notifications, payments, PDF, Excel, chatbot, reminders
        │ SQL (mysql-connector)                 │ REST / SMTP (optional)
MySQL 8 database (17 tables)          SMTP server · Twilio SMS · Razorpay · Jitsi Meet · Google Maps
```

### 2.2 Product functions
1. Public website: home sections, departments, doctor directory and profiles, health blog, FAQ, contact form with map, global search, chatbot, emergency contact.
2. Authentication: registration with email OTP verification, login with password or OTP, password reset, logout.
3. Patient portal: profile and medical history, doctor search and filters, booking (clinic or video), payment, cancellation with refund, rescheduling, PDF slip, prescriptions, reviews, notifications and reminders.
4. Doctor portal: dashboard, slot generation, leave days, appointments, prescriptions, patient history, earnings, profile.
5. Admin portal: dashboard charts and KPIs, management of doctors, departments, patients, payments, reviews, announcements, blog and messages, and reports with Excel/PDF export.

### 2.3 User classes
| User | Description | Frequency | Technical skill |
|---|---|---|---|
| Visitor | Anyone browsing the public site | High | Basic |
| Patient | Registered visitor who books care | High | Basic |
| Doctor | Consultant created by the admin | Daily | Basic |
| Admin | Hospital staff managing the system | Daily | Moderate |

### 2.4 Operating environment
- **Client:** current Chrome, Edge, Firefox or Safari on desktop or mobile (responsive down to 360 px).
- **Server:** Windows or Linux with Python 3.10+, Flask 3, MySQL 8.x (or MariaDB 10.3+).
- **Network:** the browser loads Bootstrap, icons, fonts, Chart.js and the Google Map from CDNs.

### 2.5 Constraints
- The technology stack is fixed by the brief: HTML, CSS, JavaScript, Bootstrap 5, Flask and MySQL.
- Payment gateways must run in **test mode** only, because this is an academic project.
- No secrets in source code. All keys come from environment variables.
- The system must be fully demonstrable **offline from third-party accounts** (demo mode).

### 2.6 Assumptions and dependencies
- The server clock is correct. It decides what is "past" and when reminders are due.
- Doctors are added by the admin and cannot self-register.
- External services (SMTP, Twilio, Razorpay, Jitsi, Google Maps) may be unavailable. Their failure must not break core booking.

---

## 3. Specific requirements

### 3.1 Functional requirements

#### 3.1.1 Public website (PUB)
| ID | Requirement | Priority |
|---|---|---|
| FR-1 | The home page shall show a navbar, hero banner with doctor search, statistics, About Us, Departments, Our Doctors (photo, rating, fee, next availability), Testimonials, Health Blog, FAQ, Contact form with Google Map and footer. | High |
| FR-2 | The site shall provide a dark-mode toggle whose choice persists between visits, and shall default to the operating-system preference. | Medium |
| FR-3 | Every page shall show an emergency button that opens one-tap call links for the ambulance and the emergency desk. | High |
| FR-4 | A chatbot shall answer common questions (booking, cancellation, payments, video visits, timings, location, departments, fees). Department and fee answers come from live data. | Medium |
| FR-5 | A global search shall return matching doctors, departments and blog posts. | Medium |
| FR-6 | Visitors shall be able to read health-blog articles, filtered by category. | Low |
| FR-7 | Visitors shall be able to submit the contact form. Admins shall be notified. | Medium |

#### 3.1.2 Authentication (AUTH)
| ID | Requirement | Priority |
|---|---|---|
| FR-8 | Patients shall register with name, email, 10-digit mobile number, optional gender and a password of at least 8 characters containing letters and digits. | High |
| FR-9 | After registration the system shall email a 6-digit OTP. The account is usable only after the OTP is verified. | High |
| FR-10 | OTPs shall be stored hashed, expire after 10 minutes, allow at most 5 attempts and be resendable only after 60 seconds. | High |
| FR-11 | Users shall be able to log in with email and password, or with an emailed OTP. | High |
| FR-12 | Users shall be able to reset a forgotten password using an emailed OTP. | High |
| FR-13 | Deactivated accounts shall not be able to log in. Login errors shall not reveal whether an email is registered. | High |
| FR-14 | Each page shall be accessible only to its permitted role(s). Users shall access only their own records. | High |

#### 3.1.3 Patient (PAT)
| ID | Requirement | Priority |
|---|---|---|
| FR-15 | Patients shall maintain a profile (photo, phone, gender, DOB, blood group, address, emergency contact) and change their password. | Medium |
| FR-16 | Patients shall maintain medical history entries of type condition, allergy, surgery or medication. | Medium |
| FR-17 | Patients shall search doctors by name or specialty and filter by department, maximum fee, minimum rating, availability (today, next 7 days, a specific date) and video-visit support, with sorting by rating, earliest availability, fee and experience. | High |
| FR-18 | A doctor profile shall show qualifications, bio, languages, rating breakdown, reviews, upcoming leave and free slots for the next 14 days. | High |
| FR-19 | Patients shall book a free future slot as an *in-clinic* or *video* visit (video only if the doctor offers it), with an optional reason. | High |
| FR-20 | **The system shall never allow two active appointments on one slot, including when requests arrive at the same moment.** | Critical |
| FR-21 | The system shall prevent a patient from holding two booked appointments at overlapping times. | High |
| FR-22 | Patients shall pay online after booking, or choose to pay at the clinic (in-clinic only). Video visits must be prepaid, and the video link is shown only after payment. | High |
| FR-23 | Patients shall cancel an upcoming appointment before it starts. The slot is freed and any online payment is refunded. | High |
| FR-24 | Patients shall reschedule an upcoming appointment to another free slot of the same doctor. The payment carries over. | High |
| FR-25 | Patients shall download a PDF appointment slip, and view or download the PDF prescription for completed visits. | High |
| FR-26 | Patients shall rate (1–5 stars) and review a doctor once per completed visit, and may edit that review. | Medium |
| FR-27 | Patients shall receive in-app, email and SMS notifications for booking, payment, cancellation, rescheduling and prescriptions, and a reminder 24 hours before each appointment. | High |

#### 3.1.4 Doctor (DOC)
| ID | Requirement | Priority |
|---|---|---|
| FR-28 | The dashboard shall show today's appointments, the next patient (with a video-call link), counts of upcoming appointments, free slots and patients, this month's earnings, recent reviews and announcements. | High |
| FR-29 | Doctors shall generate slots for 1–30 consecutive days with a time range and a duration of 10–60 minutes. Past times, overlaps, leave days and (optionally) Sundays are skipped. | High |
| FR-30 | Doctors shall delete free slots that have no appointment history. | Medium |
| FR-31 | Doctors shall mark leave days. Free slots on that day are removed, new slots are blocked, and leave is refused if the day has booked appointments. | High |
| FR-32 | Doctors shall list and filter their appointments (status, date, visit type, patient name) and mark them completed. | High |
| FR-33 | Doctors shall write or edit a digital prescription (diagnosis, multiple medicines with dosage, frequency, duration and instructions, advice, follow-up date). Saving completes the visit and notifies the patient. | High |
| FR-34 | Doctors shall view the history (profile, medical history, past visits, diagnoses) of patients who have consulted them, and only those patients. | High |
| FR-35 | Doctors shall view an earnings summary: this month, last month, all time, pending, refunded, a monthly chart, totals by payment method and recent transactions. | Medium |

#### 3.1.5 Admin (ADM)
| ID | Requirement | Priority |
|---|---|---|
| FR-36 | The dashboard shall show KPIs and charts: appointments per day, monthly revenue and top doctors. Each chart shall also be viewable as a table. | High |
| FR-37 | Admins shall add, edit (including photo) and activate or deactivate doctors. The user and doctor records are created atomically. | High |
| FR-38 | Admins shall add, edit and delete departments. A department with doctors cannot be deleted. | High |
| FR-39 | Admins shall search patients, view their details and appointments, and block or unblock accounts. | Medium |
| FR-40 | Admins shall list and filter appointments and payments, and refund successful payments. | High |
| FR-41 | Admins shall hide, show or delete reviews. Hidden reviews do not count toward ratings. | Medium |
| FR-42 | Admins shall publish announcements to everyone, patients or doctors. Each one triggers in-app notifications. | Medium |
| FR-43 | Admins shall create, edit, publish and delete blog posts. | Low |
| FR-44 | Admins shall read contact messages and the log of all emails and SMS. | Medium |
| FR-45 | Admins shall generate reports for a date range (by status, department, doctor and revenue) and export them to Excel and PDF. | High |

### 3.2 Non-functional requirements
| ID | Category | Requirement |
|---|---|---|
| NFR-1 | Performance | Pages shall respond in under 1 s on a local server for normal loads. The booking transaction shall hold its row lock for under 100 ms. |
| NFR-2 | Security | Passwords and OTPs shall be stored only as salted hashes (PBKDF2/scrypt). |
| NFR-3 | Security | All state-changing requests shall require a valid CSRF token. All SQL shall be parameterised. |
| NFR-4 | Security | The session cookie shall be HttpOnly and SameSite=Lax. Redirect targets shall be same-site only. Uploads shall be restricted to images of at most 2 MB, with server-generated file names. |
| NFR-5 | Security | Payment success shall be accepted only after server-side HMAC signature verification. Amounts shall come from the database, never from the client. |
| NFR-6 | Integrity | Booking, cancellation, rescheduling, payment and doctor creation shall be atomic transactions. Foreign keys and unique constraints shall enforce data rules. |
| NFR-7 | Reliability | Failure of email, SMS or the payment gateway shall not crash any page. Failures are logged. |
| NFR-8 | Usability | The UI shall be responsive (≥ 360 px), support light and dark themes, give feedback for every action, and respect `prefers-reduced-motion`. |
| NFR-9 | Accessibility | Status shall never be shown by colour alone (icon and text). Charts shall have a table view. Form fields shall have labels. Contrast shall meet WCAG AA for text. |
| NFR-10 | Maintainability | The code shall be modular (blueprints + services), commented and configurable through environment variables. |
| NFR-11 | Portability | The system shall run on Windows and Linux, MySQL 8 or MariaDB 10.3+. |
| NFR-12 | Testability | Automated smoke and end-to-end tests shall cover every page and core flow. |

### 3.3 External interfaces
| Interface | Protocol | Used for |
|---|---|---|
| SMTP server (e.g. Gmail) | SMTP + STARTTLS | OTPs, confirmations, reminders |
| Twilio REST API | HTTPS | SMS confirmations and reminders |
| Razorpay Orders and Checkout | HTTPS + checkout.js | Test-mode online payments and refunds |
| Jitsi Meet | HTTPS link | Video consultation rooms |
| Google Maps embed | HTTPS iframe | Hospital location map |

### 3.4 Data requirements
17 tables: `users, otp_codes, departments, doctors, doctor_leaves, time_slots, appointments, payments, prescriptions, prescription_items, medical_history, reviews, notifications, announcements, blog_posts, contact_messages, message_log` (see the ER diagram).

Key rules enforced by the database:
- `users.email`, `departments.name` and `blog_posts.slug` are UNIQUE.
- `time_slots (doctor_id, slot_date, start_time)` is UNIQUE, with `CHECK end_time > start_time`.
- `doctor_leaves (doctor_id, leave_date)` is UNIQUE.
- `appointments.active_slot_id` (a generated column) is UNIQUE, which enforces **one active appointment per slot**.
- `reviews.appointment_id` is UNIQUE (one review per visit), with `CHECK rating BETWEEN 1 AND 5`.
- `prescriptions.appointment_id` is UNIQUE (one prescription per visit).

---

## 4. Requirement traceability
| Requirements | Implementation | Test cases |
|---|---|---|
| FR-1 – FR-7 | routes/main.py, services/chatbot.py, templates/public, base.html | TC-01 – TC-12 |
| FR-8 – FR-14 | routes/auth.py, services/otp.py, services/security.py | TC-13 – TC-24 |
| FR-15 – FR-27 | routes/patient.py, routes/payment.py, services/payments.py, pdfs.py, notify.py, reminders.py | TC-25 – TC-50 |
| FR-28 – FR-35 | routes/doctor.py | TC-51 – TC-60 |
| FR-36 – FR-45 | routes/admin.py, services/excel.py, pdfs.py | TC-61 – TC-74 |
| NFR-1 – NFR-12 | config.py, db.py, security.py, static/css | TC-75 – TC-84 |
