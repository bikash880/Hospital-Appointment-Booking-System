# Test Plan and Test Cases: MediBook v2

## 1. Test approach
| Level | What | How |
|---|---|---|
| Unit / component | Service functions (OTP, signature verify, chatbot intents, slot overlap) | Exercised through the automated suites |
| Smoke | Every page renders for every role (62 URLs) | `tests/smoke_test.py` (Flask test client + real MySQL) |
| System / functional | End-to-end flows over real HTTP with real CSRF tokens | `tests/e2e_test.py`: **90 automated checks** |
| Concurrency | Two patients book the same slot at the same instant, 5 rounds | Threads with a barrier inside `e2e_test.py` |
| Security | CSRF, SQL injection, access control, ownership, open redirect, hashing | Inside `e2e_test.py` |
| UI / browser | Dark mode, animations, chatbot window, modals, chart table toggle, form helpers, double-click protection, JS errors | **45 browser checks** driven in Microsoft Edge with Playwright + screenshots at 1400 px and 390 px |

**Environment:** Windows 11 · Python 3.13 · Flask 3 · MySQL 8.4.9 · Microsoft Edge (headless) · fresh `schema.sql` data.
**Techniques:** equivalence partitioning, boundary value analysis, negative testing, state-transition testing (appointment lifecycle), concurrency testing.

**Status legend:**
- **Pass (A)**: verified by the automated suite on 26 Nov 2026 (90/90 passed).
- **Pass (B)**: verified by the automated browser tests in Edge (45/45 passed).
- **Pass (V)**: verified visually from screenshots.

---

## 2. Public website (FR-1 – FR-7)
| TC | Scenario | Steps / input | Expected result | Result |
|---|---|---|---|---|
| TC-01 | Home page sections | Open `/` | Navbar, hero + search, stats, About, Departments, Doctors, Testimonials, Blog, FAQ, Contact form, Google Map and footer are all present | Pass (A) |
| TC-02 | Dark mode toggle | Click the moon icon, reload the page | Whole site switches to the dark palette; the choice persists after reload | Pass (V) |
| TC-03 | Responsive layout | View at 390 px width | Hamburger menu, single column, no sideways scrolling | Pass (V) |
| TC-04 | Emergency button | Click the red floating button | Modal with "Call Ambulance 108" and "Hospital Emergency" `tel:` links | Pass (B) |
| TC-05 | Chatbot: booking question | Ask "how do I book an appointment" | Step-by-step answer with a link to Find Doctors | Pass (A) |
| TC-06 | Chatbot: live data | Ask "cardiology doctors", then "what are the fees" | Lists the Cardiology doctors from the DB; fee range ₹300–₹1000 | Pass (A) |
| TC-07 | Chatbot: emergency and fallback | Ask "it's an emergency", then "qwerty" | 108 / emergency number; then a "didn't get that" reply with suggestion buttons | Pass (A) |
| TC-08 | Chatbot: word matching | Ask "cancel my appointment" | Cancellation answer (not mistaken for the "ENT" department) | Pass (A) |
| TC-09 | Global search | Search "migraine" | The blog post "Managing Migraine" is listed | Pass (A) |
| TC-10 | Doctor photo fallback | Open a doctor with no photo | Generated SVG portrait is shown | Pass (A) |
| TC-11 | Blog category filter | `/blog?category=Cardiology` | Only Cardiology posts | Pass (A) |
| TC-12 | Contact form | Submit the form on the home page | Success message; admins get a "New contact message" notification | Pass (A) |

## 3. Authentication (FR-8 – FR-14)
| TC | Scenario | Steps / input | Expected result | Result |
|---|---|---|---|---|
| TC-13 | Weak password (boundary) | Register with password "weak" | "Password must be at least 8 characters" | Pass (A) |
| TC-14 | Valid registration | Valid name, email, 10-digit mobile, "secure123" ×2, terms ticked | OTP page; code emailed (shown on screen in demo mode); verification email logged | Pass (A) |
| TC-15 | OTP stored securely | Inspect `otp_codes.code_hash` | Starts with `pbkdf2:`/`scrypt:`, never the plain code | Pass (A) |
| TC-16 | Wrong OTP | Enter an incorrect code | "Incorrect code"; attempts incremented | Pass (A) |
| TC-17 | Resend cool-down | Click "Resend" immediately | "Please wait N seconds" | Pass (A) |
| TC-18 | Correct OTP | Enter the right code | "Email verified"; `email_verified = 1`; logged in | Pass (A) |
| TC-19 | OTP expiry / attempt limit | Wait more than 10 min, or enter 5 wrong codes | "Code has expired" / "Too many wrong attempts" | Pass (A) |
| TC-20 | Wrong password | Valid email + wrong password | "Invalid email or password" (same message for an unknown email) | Pass (A) |
| TC-21 | Passwordless OTP login | Login with OTP → ravi@example.com → code | Logged in as Ravi | Pass (A) |
| TC-22 | Forgot / reset password | Forgot → code → new password "newpass123" | "Password changed"; the new password works | Pass (A) |
| TC-23 | Deactivated account | Admin deactivates a doctor; the doctor logs in | "Your account has been deactivated" | Pass (A) |
| TC-24 | Role isolation | Patient opens `/admin/dashboard` | "You are not authorised", redirected | Pass (A) |

## 4. Patient (FR-15 – FR-27)
| TC | Scenario | Steps / input | Expected result | Result |
|---|---|---|---|---|
| TC-25 | Filter by department | `/doctors?department=1` | Only Cardiology doctors | Pass (A) |
| TC-26 | Filter by max fee | max fee ₹500 | Includes Dr. Sameer (₹300); excludes Dr. Vikram (₹1000) | Pass (A) |
| TC-27 | Filter by min rating | 4.4★ and above | Exactly the doctors whose live average is ≥ 4.4 are listed (sample averages range from about 3.3 to 4.5) | Pass (A) |
| TC-28 | Filter video only | Toggle "Video consultation only" | Doctors without video (e.g. Dr. Rohan) are hidden | Pass (A) |
| TC-29 | Availability + sort | Next 7 days, sort Fee: low to high | Only doctors with free slots; cheapest first | Pass (A) |
| TC-30 | Update profile | Edit blood group / DOB and save | "Profile updated" | Pass (A) |
| TC-31 | Add medical history | Allergy "Peanuts" | Entry listed; visible to treating doctors | Pass (A) |
| TC-32 | Video booking forces prepayment | Book Video + choose "Pay at clinic" | Redirected to payment; a Jitsi link is generated | Pass (A) |
| TC-33 | Video link hidden until paid | Open My Appointments before paying | Link not shown | Pass (A) |
| TC-34 | Payment failure | Card 4000 0000 0000 0002 | "Payment failed"; still unpaid; a failed payment is recorded | Pass (A) |
| TC-35 | Payment success | UPI success@razorpay | Success page; status `paid`; receipt sent; video link now visible | Pass (A) |
| TC-36 | No double charge | Re-submit the payment form | Still exactly one `paid` payment | Pass (A) |
| TC-37 | In-clinic, pay at clinic | Book In-clinic + Pay at clinic | "Pay at the clinic reception"; unpaid | Pass (A) |
| TC-38 | **Concurrent double booking** | Two patients POST the same slot at the same instant (5 rounds) | Exactly one wins each round; the other sees "just booked by someone else"; the DB has 1 active row per slot | **Pass (A) 5/5** |
| TC-39 | Booked slot hidden | Second patient opens the doctor profile | Booked time not offered | Pass (A) |
| TC-40 | Patient time clash | Book a second doctor at the same date and time | "You already have another appointment at this time" | Pass (A) |
| TC-41 | Past slot | Force-post a past slot id | "You cannot book a slot in the past" | Pass (A) |
| TC-42 | Reschedule | Choose a new slot | Appointment moved; old slot freed; new slot booked; reminder reset | Pass (A) |
| TC-43 | Cancel paid appointment | Cancel → confirm | Status `cancelled`; payment + appointment `refunded`; slot freed; notifications sent | Pass (A) |
| TC-44 | Ownership: cancel | Patient A POSTs cancel on B's appointment | B's appointment unchanged | Pass (A) |
| TC-45 | Ownership: slip | Patient A opens B's slip URL | 404 | Pass (A) |
| TC-46 | PDF slip | Download the slip | Valid PDF (`%PDF`) with details | Pass (A) |
| TC-47 | Review completed visit | Rate 5★ + comment | Review saved; doctor notified; rating updated | Pass (A) |
| TC-48 | Review not allowed early | Review a still-booked appointment | Rejected; no review row | Pass (A) |
| TC-49 | Notifications | After booking and payment | Bell shows "Appointment booked" and "Payment received"; SMS logged | Pass (A) |
| TC-50 | 24 h reminders | `flask --app app send-reminders`, run twice | First run sends email + SMS + in-app; second run "Sent 0" (no duplicates) | Pass (A) |


## 5. Doctor (FR-28 – FR-35)
| TC | Scenario | Steps / input | Expected result | Result |
|---|---|---|---|---|
| TC-51 | Dashboard | Log in as arjun@hospital.com | Today's schedule, next patient, stats, reviews | Pass (A) |
| TC-52 | Add leave | Leave date in 31 days | "Leave added"; free slots that day removed | Pass (A) |
| TC-53 | Multi-day slot generation | 3 days, 14:00–16:00, 30 min, leave on day 2 | 4 slots per working day; none on the leave day or Sundays | Pass (A) |
| TC-54 | Overlap skipped | Re-generate 14:00–17:00 on the same day | "2 slot(s) created, 4 skipped" | Pass (A) |
| TC-55 | Invalid range | From 12:00 to 10:00 | "End time must be after start time" | Pass (A) |
| TC-56 | Leave blocked by bookings | Leave on a day with booked appointments | "You have N booked appointment(s)…" | Pass (A) |
| TC-57 | Digital prescription | Diagnosis + 2 medicines (+1 blank row) | 2 items saved; visit `completed`; patient notified | Pass (A) |
| TC-58 | Prescription PDF | Download as the doctor | Valid PDF | Pass (A) |
| TC-59 | Privacy | Open another doctor's prescription / an unrelated patient's history | 404 | Pass (A) |
| TC-60 | Earnings | Open Earnings | Stat tiles, monthly chart (with table view), transactions | Pass (A) + (V) |

## 6. Admin (FR-36 – FR-45)
| TC | Scenario | Steps / input | Expected result | Result |
|---|---|---|---|---|
| TC-61 | Dashboard charts | Open the admin dashboard | 3 charts (per-day line, top-doctors bar, monthly revenue bar) + KPI tiles | Pass (A) + (V) |
| TC-62 | Chart table view | Click "Table" on a chart | The same data appears as a table | Pass (B) |
| TC-63 | Add department | "Ophthalmology", icon eye | Listed; appears on the public site | Pass (A) |
| TC-64 | Delete department with doctors | Delete Cardiology | "Cannot delete: doctors are still assigned" | Pass (A) |
| TC-65 | Add doctor | All fields valid | Doctor listed; can log in | Pass (A) |
| TC-66 | Duplicate doctor email (atomicity) | Email arjun@hospital.com | "Already registered"; **no** orphan user row | Pass (A) |
| TC-67 | Deactivate doctor | Click Deactivate | Hidden from public search; login blocked | Pass (A) |
| TC-68 | Block patient | Block a patient account | Patient cannot log in | Pass (A) |
| TC-69 | Refund payment | Payments → Refund | Payment `refunded`; patient notified | Pass (A) |
| TC-70 | Hide review | Toggle a 5★ review | No longer counted in the doctor's rating | Pass (A) |
| TC-71 | Announcement | Audience = patients | Every active patient (and nobody else) gets a notification | Pass (A) |
| TC-72 | Blog post | Create + publish | Visible at `/blog/<slug>` | Pass (A) |
| TC-73 | Excel export | Reports → Excel | Valid .xlsx with 5 sheets | Pass (A) |
| TC-74 | PDF export | Reports → PDF | Valid PDF report | Pass (A) |

## 7. Security and non-functional (NFR-1 – NFR-12)
| TC | Scenario | Steps / input | Expected result | Result |
|---|---|---|---|---|
| TC-75 | CSRF | POST /login without a token | HTTP 400 "form expired" page | Pass (A) |
| TC-76 | SQL injection: login | Email `' OR '1'='1` | "Invalid email or password" | Pass (A) |
| TC-77 | SQL injection: search | `'; DROP TABLE users;--` | Normal page; tables intact | Pass (A) |
| TC-78 | Password storage | `SELECT password_hash FROM users` | All hashed (`pbkdf2:`/`scrypt:`) | Pass (A) |
| TC-79 | Open redirect | `/login?next=https://evil.example.com` then log in | Redirect stays on-site | Pass (A) |
| TC-80 | Safe redirect honoured | `/login?next=/patient/profile` then log in | Lands on the profile page | Pass (A) |
| TC-81 | XSS | Review comment `<script>alert(1)</script>` | Shown as text, not executed (Jinja auto-escape) | Pass (A) |
| TC-82 | Upload restriction | Upload `shell.php` or a 5 MB image as the profile photo | Rejected ("must be PNG/JPG…" / 413 page) | Pass (A) |
| TC-83 | DB integrity | After all tests: slots with more than 1 active appointment | 0 rows | Pass (A) |
| TC-84 | External service down | Run with `MAIL_SERVER` pointing at a dead server; register, then book | Pages still work; the user is told the email could not be sent (no false "we sent a code", OTP not shown); booking succeeds; email logged as `failed` | Pass (B) |

---

## 8. Test summary
| Module | Cases | Passed |
|---|---|---|
| Public website | 12 | 12 |
| Authentication | 12 | 12 |
| Patient | 26 | 26 |
| Doctor | 10 | 10 |
| Admin | 14 | 14 |
| Security / NFR | 10 | 10 |
| **Total** | **84** | **84** |

**Defects found and fixed during testing:** chart data key clashing with Jinja's `dict.values` (admin dashboard crash); sample data giving visit history to only 3 of 6 patients; double-click on *Confirm* showing a misleading "booked by someone else"; double-click on *Pay* showing a 404 instead of the receipt; the double-submit guard crashing on payment forms (an input named `method` shadows `form.method`); false "we sent a code" message when SMTP is down; missing `/favicon.ico`; horizontal overflow on phones.

The automated suites (`tests/smoke_test.py`: 62 pages, 0 failures; `tests/e2e_test.py`: 90/90) can be re-run at any time; see the README. Re-run them before the final demo.
