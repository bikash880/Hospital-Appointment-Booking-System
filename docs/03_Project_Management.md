# Project Management: MediBook v2

**Process model:** Incremental (iterative waterfall). Requirements and architecture are fixed first. Features are then delivered in **four increments**, each fully tested before the next:
1. Core: auth, booking with double-booking protection, roles.
2. Patient experience: OTP, payments, PDFs, reschedule, reviews.
3. Clinical and admin: prescriptions, leaves, earnings, reports, charts.
4. Website and engagement: public site, blog, chatbot, notifications, dark mode.

This suits a fixed semester deadline with a scope that grew from the basic v1.

**Team (assumed):** 4 members. M1 is the project lead and backend developer (booking, payments). M2 is the backend and database developer (schema, doctor/admin modules). M3 is the frontend developer (UI, dark mode, charts, chatbot). M4 handles QA and documentation (tests, SRS, diagrams). Replace these with your real team members' names.

**Duration:** 16 weeks, from 3 Aug 2026 to 22 Nov 2026.

---

## 1. Work breakdown structure

| WBS | Task | Owner | Weeks | Depends on |
|---|---|---|---|---|
| **1** | **Planning & requirements** | | | |
| 1.1 | Feasibility study, scope, team plan | M1 | W1 | – |
| 1.2 | Requirement gathering, SRS v1 | M1, M4 | W2 | 1.1 |
| **2** | **Design** | | | |
| 2.1 | Use case, class, sequence, activity diagrams | M4, M1 | W3 | 1.2 |
| 2.2 | ER diagram, normalisation, schema.sql + sample data | M2 | W3–W4 | 1.2 |
| 2.3 | UI wireframes, design system (colours, dark mode) | M3 | W3–W4 | 1.2 |
| **3** | **Increment 1: core** | | | |
| 3.1 | Project setup, DB layer, RBAC, CSRF | M2 | W5 | 2.2 |
| 3.2 | Booking transaction + double-booking guard | M1 | W5–W6 | 3.1 |
| **4** | **Increment 2: patient** | | | |
| 4.1 | OTP registration/login/reset, email & SMS service | M2 | W6 | 3.1 |
| 4.2 | Razorpay test mode + demo gateway, refunds | M1 | W7 | 3.2 |
| 4.3 | Cancel / reschedule, PDF slip, reviews, profile & history | M1, M3 | W7–W8 | 3.2 |
| **5** | **Increment 3: doctor & admin** | | | |
| 5.1 | Slots, leaves, prescriptions, patient history, earnings | M2 | W8–W9 | 3.2 |
| 5.2 | Admin CRUD, moderation, announcements, blog | M2, M3 | W9–W10 | 3.1 |
| 5.3 | Dashboard charts, reports, Excel/PDF export | M1 | W10 | 5.1 |
| **6** | **Increment 4: website** | | | |
| 6.1 | Public pages, doctor directory & filters, map | M3 | W6–W9 | 2.3 |
| 6.2 | Chatbot, notifications, reminders, dark mode, animations | M3, M1 | W10–W11 | 6.1 |
| **7** | **Testing** | | | |
| 7.1 | Unit/integration tests per increment | M4 | W6–W11 | each increment |
| 7.2 | System, security and concurrency testing (automated e2e) | M4, M1 | W12 | 6.2 |
| 7.3 | UAT, bug fixing, responsive & dark-mode checks | All | W13 | 7.2 |
| **8** | **Delivery** | | | |
| 8.1 | Documentation: SRS v2, diagrams, user guide, report | M4 | W11–W15 | 7.2 |
| 8.2 | Presentation, demo rehearsal, final submission | All | W15–W16 | 7.3 |

---

## 2. Gantt chart

```mermaid
gantt
    title MediBook v2 - Project Schedule (3 Aug - 22 Nov 2026)
    dateFormat  YYYY-MM-DD
    axisFormat  %d %b

    section Planning
    Feasibility & scope              :a1, 2026-08-03, 7d
    Requirements & SRS               :a2, after a1, 7d
    M1 SRS sign-off                  :milestone, m1, 2026-08-16, 0d

    section Design
    UML diagrams                     :b1, 2026-08-17, 7d
    ER + schema + sample data        :b2, 2026-08-17, 14d
    UI wireframes & design system    :b3, 2026-08-17, 14d
    M2 Design review                 :milestone, m2, 2026-08-30, 0d

    section Increment 1 - Core
    Setup, DB layer, RBAC, CSRF      :c1, 2026-08-31, 7d
    Booking + double-booking guard   :crit, c2, 2026-08-31, 14d

    section Increment 2 - Patient
    OTP auth, email & SMS            :d1, 2026-09-07, 7d
    Payments (Razorpay/demo)         :crit, d2, 2026-09-14, 7d
    Cancel, reschedule, PDF, reviews :d3, 2026-09-14, 14d

    section Increment 3 - Doctor & Admin
    Slots, leaves, Rx, earnings      :e1, 2026-09-21, 14d
    Admin CRUD & moderation          :e2, 2026-09-28, 14d
    Charts, reports, Excel/PDF       :e3, 2026-10-05, 7d

    section Increment 4 - Website
    Public pages & doctor filters    :f1, 2026-09-07, 28d
    Chatbot, notifications, dark mode:f2, 2026-10-05, 14d
    M3 Feature complete              :milestone, m3, 2026-10-18, 0d

    section Testing
    Unit/integration per increment   :g1, 2026-09-07, 42d
    System, security, concurrency    :crit, g2, 2026-10-19, 7d
    UAT & bug fixing                 :g3, 2026-10-26, 7d
    M4 Testing complete              :milestone, m4, 2026-11-01, 0d

    section Delivery
    Documentation & report           :h1, 2026-10-12, 35d
    Presentation & demo              :h2, 2026-11-09, 14d
    M5 Final submission              :milestone, m5, 2026-11-22, 0d
```

### Week-by-week view (for the printed report)

| Task | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Feasibility & SRS | ██ | ██ | | | | | | | | | | | | | | |
| Design (UML, ER, UI) | | | ██ | ██ | | | | | | | | | | | | |
| Core + booking guard | | | | | ██ | ██ | | | | | | | | | | |
| OTP, email/SMS | | | | | | ██ | | | | | | | | | | |
| Payments, cancel, reschedule, PDF | | | | | | | ██ | ██ | | | | | | | | |
| Doctor module | | | | | | | | ██ | ██ | | | | | | | |
| Admin, charts, reports | | | | | | | | | ██ | ██ | | | | | | |
| Public website | | | | | | ██ | ██ | ██ | ██ | | | | | | | |
| Chatbot, notifications, dark mode | | | | | | | | | | ██ | ██ | | | | | |
| Unit/integration tests | | | | | | ██ | ██ | ██ | ██ | ██ | ██ | | | | | |
| System & concurrency tests | | | | | | | | | | | | ██ | | | | |
| UAT & bug fixing | | | | | | | | | | | | | ██ | | | |
| Documentation | | | | | | | | | | | ██ | ██ | ██ | ██ | ██ | |
| Presentation & submission | | | | | | | | | | | | | | | ██ | ██ |

**Milestones:** M1 SRS sign-off (W2) · M2 Design review (W4) · M3 Feature complete (W11) · M4 Testing complete (W13) · M5 Final submission (W16).
**Critical path:** SRS → schema → booking guard → payments → system & concurrency testing → submission.

---

## 3. COCOMO cost estimation

### 3.1 Size (measured from the delivered code)
| Component | Files | LOC |
|---|---|---|
| Python (app, config, db, 6 route modules, 12 service modules, 2 test scripts) | 24 | 3,561 |
| HTML / Jinja2 templates | 50 | 2,917 |
| SQL schema + sample data | 1 | 453 |
| CSS | 1 | 317 |
| JavaScript | 2 | 275 |
| **Total** | **78** | **7,523 LOC = 7.523 KLOC** |

**Mode: Organic.** The team is small and co-located, the requirements are well understood, there are no hardware or real-time constraints, and the technology is familiar.

### 3.2 Basic COCOMO
Organic constants: **a = 2.4, b = 1.05, c = 2.5, d = 0.38**

| Quantity | Formula | Working | Result |
|---|---|---|---|
| Effort (E) | a·KLOC^b | 2.4 × 7.523^1.05 = 2.4 × 8.322 | **19.97 person-months** |
| Development time (D) | c·E^d | 2.5 × 19.97^0.38 = 2.5 × 3.120 | **7.80 months** |
| Average staff (P) | E / D | 19.97 / 7.80 | **≈ 2.6 persons** |
| Productivity | KLOC / E | 7,523 / 19.97 | **≈ 377 LOC/PM** |

### 3.3 Intermediate COCOMO
Organic constants: **a = 3.2, b = 1.05**. Nominal effort = 3.2 × 8.322 = **26.63 PM**.

| Cost driver | Rating | Multiplier | Justification |
|---|---|---|---|
| RELY: required reliability | High | 1.15 | Booking and payment errors affect patients and money |
| DATA: database size | Low | 0.94 | DB bytes / program LOC ratio is small |
| CPLX: product complexity | High | 1.15 | Concurrency control, payment signatures, external APIs, PDF/Excel |
| AEXP: application experience | Low | 1.13 | First healthcare/payments project |
| LEXP: language experience | Low | 1.07 | Team is new to Flask |
| TOOL: software tools | High | 0.91 | VS Code, Git, MySQL Workbench, automated tests |
| MODP: modern practices | High | 0.91 | Blueprints, services layer, code reviews |
| All other drivers | Nominal | 1.00 | – |
| **EAF** | | **1.245** | product of the multipliers |

| Quantity | Working | Result |
|---|---|---|
| Effort | 26.63 × 1.245 | **33.15 person-months** |
| Time | 2.5 × 33.15^0.38 = 2.5 × 3.782 | **9.46 months** |
| Staff | 33.15 / 9.46 | **≈ 3.5 persons** |

### 3.4 Cost (assumed ₹25,000 per person-month, fresher rate)
| Model | Effort | Cost |
|---|---|---|
| Basic COCOMO | 19.97 PM | **≈ ₹4,99,300** |
| Intermediate COCOMO | 33.15 PM | **≈ ₹8,28,600** |

### 3.5 Interpretation
COCOMO predicts about 8–9.5 months for 2.6–3.5 full-time people. The plan uses 4 students for 16 weeks (3.7 months). Working part-time (about 50%) alongside other courses, that is roughly **7.4 person-months**, well below the estimate. Three factors close the gap:
1. Bootstrap, Flask, ReportLab, Chart.js and the Razorpay/Jitsi services replace code that COCOMO assumes is written by hand.
2. The incremental model lets UI and backend work run in parallel.
3. Automated tests shorten testing.

Because COCOMO-81 is calibrated on 1970s–80s industrial projects, treat these figures as an upper bound. The schedule pressure (SCED) is the main project risk (see R3).

---

## 4. Risk analysis

Probability (P) and impact (I) are scored 1–5. **Exposure = P × I**: 12 or more is High, 6–11 is Medium, 5 or less is Low.

| ID | Risk | Category | P | I | Exp. | Mitigation (proactive) | Contingency (reactive) |
|---|---|---|---|---|---|---|---|
| R1 | Two patients book the same slot simultaneously | Technical | 3 | 5 | **15 H** | Row lock (`FOR UPDATE`), conditional update, `UNIQUE(active_slot_id)`. Automated 5-round concurrency test | The DB constraint rejects the duplicate and the user sees a friendly message |
| R2 | Payment marked paid without real payment (tampered client) | Security | 3 | 5 | **15 H** | Amount from DB only, server-side HMAC signature check, idempotent payment recording | Admin refund/void, payments log audit |
| R3 | Schedule slip (exams, scope growth from v1 to v2) | Schedule | 4 | 4 | **16 H** | Incremental delivery, MoSCoW priorities, 2 buffer weeks, weekly reviews | Drop Could-haves (blog, chatbot extras) and keep the critical path |
| R4 | Third-party outage (SMTP, Twilio, Razorpay) or no API keys for the demo | External | 4 | 3 | **12 H** | Demo mode: OTP shown on screen, messages logged, built-in test gateway. Failures are caught and logged | Demo fully offline from third parties |
| R5 | Security flaws (SQLi, CSRF, XSS, broken access control) | Security | 3 | 4 | **12 H** | Parameterised SQL, Flask-WTF CSRF, Jinja auto-escaping, role decorator + ownership checks, hashed passwords/OTPs | Security test cases TC-75 – TC-82, code review |
| R6 | Team inexperienced with Flask, MySQL transactions and payment APIs | Personnel | 4 | 3 | **12 H** | Week-1 workshops, pair programming on the booking and payment code | Simplify (demo gateway only), faculty guidance |
| R7 | Requirement changes by the evaluator | Requirements | 3 | 3 | 9 M | SRS sign-off, change-request log, modular design | Absorb in buffer weeks |
| R8 | Data loss / corruption | Technical | 2 | 4 | 8 M | FKs, transactions, regular `mysqldump`, Git | Restore the dump or re-run `schema.sql` |
| R9 | OTP brute force / email abuse | Security | 2 | 4 | 8 M | 6-digit random codes, 10-min expiry, 5 attempts, 60 s resend cool-down, generic messages | Lock the account via admin, rotate SECRET_KEY |
| R10 | Environment differences (MySQL vs MariaDB, Windows `localhost` IPv6 delay) | Technical | 3 | 2 | 6 M | `127.0.0.1` default, requirements pinned, README troubleshooting | Shared lab machine |
| R11 | Poor usability or accessibility (mobile, dark mode, colour-only status) | Product | 2 | 3 | 6 M | Responsive Bootstrap, screenshot checks at 390 px, icon+text badges, chart table view | UAT feedback week |
| R12 | Reminder job misses or duplicates reminders | Technical | 2 | 2 | 4 L | `reminder_sent` flag, single scheduler thread, manual CLI command | Run `flask send-reminders` manually |

### Risk matrix (probability × impact)
| P ↓ / I → | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| **5** | | | | | |
| **4** | | | R4, R6 | **R3** | |
| **3** | | R10 | R7 | R5 | **R1, R2** |
| **2** | | R12 | R11 | R8, R9 | |
| **1** | | | | | |

**RMMM plan:** R1, R2 and R5 are designed out through architecture and verified by automated tests. R3 and R6 are managed through scheduling and training. R4 is neutralised by demo mode. The project lead reviews the register every week and records new risks with an owner and a trigger.
