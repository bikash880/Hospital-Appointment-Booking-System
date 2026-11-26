# UML and Database Diagrams: MediBook v2

All diagrams are text-based, so you can edit and re-render them:
- **Mermaid** blocks render on GitHub, in VS Code (extension *Markdown Preview Mermaid Support*) and at **https://mermaid.live**, where *Actions → PNG/SVG* exports an image for your report.
- **PlantUML** blocks can be pasted into **https://www.plantuml.com/plantuml** to get a PNG.

Contents: 1. Use case · 2. Class · 3. ER · 4. Sequence (booking + payment, OTP registration) · 5. Activity (booking) · 6. State (appointment) · 7. DFD levels 0 and 1 · 8. Deployment

---

## 1. Use case diagram

```plantuml
@startuml
left to right direction
skinparam packageStyle rectangle
skinparam actorStyle awesome
skinparam usecase {
  BackgroundColor #EEF5FD
  BorderColor #0B6BCB
}

actor Visitor
actor Patient
actor Doctor
actor Admin
actor "Payment Gateway\n(Razorpay)" as PG <<system>>
actor "Email / SMS\nService" as MSG <<system>>
Visitor <|-- Patient

rectangle "MediBook - Hospital Appointment Booking System" {
  ' --- public ---
  usecase "Browse website\n(departments, doctors, blog, FAQ)" as UC1
  usecase "Search & filter doctors" as UC2
  usecase "Chat with MediBot" as UC3
  usecase "Emergency contact" as UC4
  usecase "Send contact message" as UC5
  ' --- auth ---
  usecase "Register" as UC6
  usecase "Verify email (OTP)" as UC7
  usecase "Login (password / OTP)" as UC8
  usecase "Reset password (OTP)" as UC9
  ' --- patient ---
  usecase "Manage profile &\nmedical history" as UC10
  usecase "Book appointment\n(clinic / video)" as UC11
  usecase "Check slot availability\n(prevent double booking)" as UC12
  usecase "Pay online" as UC13
  usecase "Cancel appointment" as UC14
  usecase "Refund payment" as UC15
  usecase "Reschedule appointment" as UC16
  usecase "Download slip / prescription PDF" as UC17
  usecase "Rate & review doctor" as UC18
  usecase "Receive notifications\n& reminders" as UC19
  ' --- doctor ---
  usecase "Manage time slots" as UC20
  usecase "Manage leave days" as UC21
  usecase "View appointments" as UC22
  usecase "Write digital prescription" as UC23
  usecase "View patient history" as UC24
  usecase "View earnings" as UC25
  ' --- admin ---
  usecase "Manage doctors" as UC26
  usecase "Manage departments" as UC27
  usecase "Manage patients" as UC28
  usecase "Manage payments" as UC29
  usecase "Moderate reviews" as UC30
  usecase "Publish announcements / blog" as UC31
  usecase "View dashboard charts" as UC32
  usecase "Export reports (Excel/PDF)" as UC33
}

Visitor --> UC1
Visitor --> UC2
Visitor --> UC3
Visitor --> UC4
Visitor --> UC5
Visitor --> UC6
Patient --> UC8
Patient --> UC9
Patient --> UC10
Patient --> UC11
Patient --> UC14
Patient --> UC16
Patient --> UC17
Patient --> UC18
Patient --> UC19
Doctor --> UC8
Doctor --> UC20
Doctor --> UC21
Doctor --> UC22
Doctor --> UC23
Doctor --> UC24
Doctor --> UC25
Admin --> UC8
Admin --> UC26
Admin --> UC27
Admin --> UC28
Admin --> UC29
Admin --> UC30
Admin --> UC31
Admin --> UC32
Admin --> UC33

UC6 ..> UC7 : <<include>>
UC11 ..> UC12 : <<include>>
UC13 ..> UC11 : <<extend>>
UC16 ..> UC12 : <<include>>
UC14 ..> UC15 : <<include>>\n(if paid)
UC29 ..> UC15 : <<include>>
UC13 --> PG
UC15 --> PG
UC7 --> MSG
UC19 --> MSG
@enduml
```

### Key use case descriptions

**UC-11 Book appointment**
| Field | Description |
|---|---|
| Actors | Patient (primary), Payment gateway, Email/SMS service |
| Precondition | The patient is logged in and verified. The doctor is active and has a free future slot. |
| Main flow | 1. The patient filters doctors and opens a profile. 2. The patient picks a date tab and a slot. 3. The system shows the confirmation page. 4. The patient chooses *In-clinic* or *Video*, enters an optional reason and chooses *Pay online* or *Pay at clinic*. 5. The system starts a transaction, locks the slot row, checks it is free, in the future and not clashing with the patient's other bookings, marks it booked and inserts the appointment (plus a video link for video visits). 6. The system commits and sends in-app, email and SMS confirmations to the patient and notifies the doctor. 7. If *Pay online*, the system goes to UC-13. |
| Alternate flows | 5a. The slot was just taken: roll back, "slot was just booked by someone else". 5b. The patient has an overlapping booking: roll back with an error. 5c. The slot is in the past: rejected. 4a. A video visit always requires online payment. |
| Postcondition | One `booked` appointment exists and `time_slots.is_booked = 1`. `UNIQUE(active_slot_id)` holds. |

**UC-13 Pay online**
| Field | Description |
|---|---|
| Main flow (Razorpay) | 1. The server creates an order for the fee taken from the database. 2. Checkout opens. 3. The patient pays. 4. Razorpay returns the payment ID and signature. 5. The server verifies the HMAC-SHA256 signature. 6. In a transaction, the system records the payment and sets the appointment to `paid`. 7. A receipt is sent and the video link is revealed. |
| Main flow (demo) | The patient enters test card/UPI details. Test success values are accepted, and failure values record a failed payment. |
| Exceptions | A signature mismatch leaves the appointment unpaid. A repeated submit does not create a second payment. |

**UC-16 Reschedule**: the system locks the appointment and the new slot, checks the new slot is free, in the future and not clashing, frees the old slot, books the new one, moves the appointment and resets its reminder. All of this happens in one transaction.

**UC-23 Write digital prescription**: the doctor enters the diagnosis, medicine rows, advice and follow-up date. The system saves the prescription and its items atomically, marks the visit *completed* and notifies the patient by in-app message and email.

---

## 2. Class diagram

The domain model has one class per table. Methods name the operations the route and service modules implement.

```mermaid
classDiagram
    direction LR
    class User {
        +int id
        +string name
        +string email
        +string phone
        -string password_hash
        +Role role
        +bool is_active
        +bool email_verified
        +date dob
        +string blood_group
        +string photo
        +login()
        +logout()
        +resetPassword()
    }
    class Patient {
        +register()
        +verifyEmail(otp)
        +searchDoctors(filters)
        +book(slot, visitType)
        +cancel(appointment)
        +reschedule(appointment, slot)
        +review(appointment, rating)
    }
    class Doctor {
        +int id
        +string specialization
        +string qualification
        +int experience_years
        +decimal consultation_fee
        +string bio
        +bool video_consult
        +generateSlots(range, duration, days)
        +addLeave(date)
        +writePrescription(appointment)
        +earnings()
    }
    class Admin {
        +manageDoctors()
        +manageDepartments()
        +refund(payment)
        +moderate(review)
        +announce()
        +exportReport(range, format)
    }
    class Department {
        +int id
        +string name
        +string icon
    }
    class TimeSlot {
        +int id
        +date slot_date
        +time start_time
        +time end_time
        +bool is_booked
        +isFuture() bool
        +overlaps(other) bool
    }
    class DoctorLeave {
        +date leave_date
        +string reason
    }
    class Appointment {
        +int id
        +VisitType visit_type
        +Status status
        +PayStatus payment_status
        +string video_link
        +bool reminder_sent
        +cancel()
        +complete()
        +moveTo(slot)
    }
    class Payment {
        +decimal amount
        +Method method
        +string gateway_order_id
        +string gateway_payment_id
        +PayState status
        +verifySignature() bool
        +refund()
    }
    class Prescription {
        +string diagnosis
        +string advice
        +date follow_up_date
        +toPDF()
    }
    class PrescriptionItem {
        +string medicine
        +string dosage
        +string frequency
        +string duration
        +string instructions
    }
    class Review {
        +int rating
        +string comment
        +bool is_approved
    }
    class MedicalHistory {
        +EntryType entry_type
        +string title
        +date since_date
    }
    class Notification {
        +string title
        +string message
        +bool is_read
    }
    class OtpCode {
        -string code_hash
        +Purpose purpose
        +datetime expires_at
        +int attempts
        +verify(code) bool
    }

    User <|-- Patient
    User <|-- Doctor
    User <|-- Admin
    Department "1" o-- "*" Doctor
    Doctor "1" *-- "*" TimeSlot
    Doctor "1" *-- "*" DoctorLeave
    Patient "1" --> "*" Appointment : books
    Doctor "1" --> "*" Appointment : attends
    TimeSlot "1" -- "0..1" Appointment : active booking
    Appointment "1" *-- "*" Payment
    Appointment "1" *-- "0..1" Prescription
    Prescription "1" *-- "1..*" PrescriptionItem
    Appointment "1" -- "0..1" Review
    Patient "1" *-- "*" MedicalHistory
    User "1" *-- "*" Notification
    User "1" ..> "*" OtpCode : verified by email
```

### Module (package) view
```mermaid
classDiagram
    class app { +create_app() +inject_globals() +send_reminders_cmd() }
    class routes_main { +index() +doctors() +doctor_profile() +blog() +search() +contact() +chatbot() +notifications() }
    class routes_auth { +register() +verify() +login() +login_otp() +forgot() +reset() +logout() }
    class routes_patient { +dashboard() +profile() +book() +appointments() +cancel() +reschedule() +slip() +prescription() +review() }
    class routes_payment { +checkout() +verify() +demo_pay() +success() }
    class routes_doctor { +dashboard() +slots() +leaves() +appointments() +prescription() +patient_history() +earnings() }
    class routes_admin { +dashboard() +doctor_form() +departments() +patients() +payments() +reviews() +announcements() +blog() +reports() +export_report() }
    class services { security · doctors · otp · notify · payments · pdfs · excel · chatbot · reminders · avatar · helpers }
    class db { +get_db() +query_all() +query_one() +execute() }
    app --> routes_main
    app --> routes_auth
    app --> routes_patient
    app --> routes_payment
    app --> routes_doctor
    app --> routes_admin
    routes_main ..> services
    routes_auth ..> services
    routes_patient ..> services
    routes_payment ..> services
    routes_doctor ..> services
    routes_admin ..> services
    services ..> db
```

---

## 3. ER diagram

```mermaid
erDiagram
    USERS ||--o| DOCTORS : "has profile"
    DEPARTMENTS ||--o{ DOCTORS : contains
    DOCTORS ||--o{ TIME_SLOTS : publishes
    DOCTORS ||--o{ DOCTOR_LEAVES : takes
    USERS ||--o{ APPOINTMENTS : "books (patient)"
    DOCTORS ||--o{ APPOINTMENTS : attends
    TIME_SLOTS ||--o{ APPOINTMENTS : "reserved by (max 1 active)"
    APPOINTMENTS ||--o{ PAYMENTS : "paid by"
    APPOINTMENTS ||--o| PRESCRIPTIONS : produces
    PRESCRIPTIONS ||--|{ PRESCRIPTION_ITEMS : lists
    APPOINTMENTS ||--o| REVIEWS : "rated in"
    USERS ||--o{ MEDICAL_HISTORY : records
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ BLOG_POSTS : authors

    USERS {
        int id PK
        varchar name
        varchar email UK
        varchar phone
        varchar password_hash
        enum role "patient|doctor|admin"
        tinyint is_active
        tinyint email_verified
        enum gender
        date dob
        varchar blood_group
        varchar address
        varchar emergency_contact
        varchar photo
    }
    OTP_CODES {
        int id PK
        varchar email
        enum purpose "verify|login|reset"
        varchar code_hash
        int attempts
        datetime expires_at
        tinyint used
    }
    DEPARTMENTS {
        int id PK
        varchar name UK
        varchar description
        varchar icon
    }
    DOCTORS {
        int id PK
        int user_id FK, UK
        int department_id FK
        varchar specialization
        varchar qualification
        int experience_years
        decimal consultation_fee
        text bio
        varchar languages
        tinyint video_consult
    }
    DOCTOR_LEAVES {
        int id PK
        int doctor_id FK
        date leave_date "UK with doctor_id"
        varchar reason
    }
    TIME_SLOTS {
        int id PK
        int doctor_id FK
        date slot_date
        time start_time
        time end_time
        tinyint is_booked
    }
    APPOINTMENTS {
        int id PK
        int patient_id FK
        int doctor_id FK
        int slot_id FK
        enum visit_type "clinic|video"
        varchar reason
        enum status "booked|cancelled|completed"
        enum payment_status "unpaid|paid|refunded"
        varchar video_link
        tinyint reminder_sent
        int active_slot_id UK "generated; NULL if cancelled"
    }
    PAYMENTS {
        int id PK
        int appointment_id FK
        decimal amount
        enum method "razorpay|demo|cash"
        varchar gateway_order_id
        varchar gateway_payment_id
        enum status "created|paid|failed|refunded"
    }
    PRESCRIPTIONS {
        int id PK
        int appointment_id FK, UK
        varchar diagnosis
        text advice
        date follow_up_date
    }
    PRESCRIPTION_ITEMS {
        int id PK
        int prescription_id FK
        varchar medicine
        varchar dosage
        varchar frequency
        varchar duration
        varchar instructions
    }
    REVIEWS {
        int id PK
        int appointment_id FK, UK
        int patient_id FK
        int doctor_id FK
        tinyint rating "1-5"
        varchar comment
        tinyint is_approved
    }
    MEDICAL_HISTORY {
        int id PK
        int patient_id FK
        enum entry_type
        varchar title
        date since_date
        varchar notes
    }
    NOTIFICATIONS {
        int id PK
        int user_id FK
        varchar title
        varchar message
        varchar link
        tinyint is_read
    }
    ANNOUNCEMENTS {
        int id PK
        varchar title
        varchar body
        enum audience "all|patient|doctor"
        tinyint is_active
    }
    BLOG_POSTS {
        int id PK
        varchar title
        varchar slug UK
        varchar category
        text content
        int author_id FK
        tinyint published
    }
    CONTACT_MESSAGES {
        int id PK
        varchar name
        varchar email
        varchar subject
        text message
        tinyint is_read
    }
    MESSAGE_LOG {
        int id PK
        enum channel "email|sms"
        varchar recipient
        varchar subject
        text body
        enum status "sent|logged|failed"
    }
```

**Normalisation:** all tables are in **3NF**. Each non-key attribute depends only on its primary key. Prescription medicines are moved to `PRESCRIPTION_ITEMS` (1NF: no repeating groups). A doctor's ratings are **derived** with `AVG()` over approved reviews rather than stored, which avoids update anomalies.

**The double-booking constraint:** `active_slot_id INT GENERATED ALWAYS AS (IF(status IN ('booked','completed'), slot_id, NULL)) STORED` with `UNIQUE(active_slot_id)`. Cancelled rows become NULL, and NULLs may repeat, so a freed slot can be rebooked. Two live bookings for one slot are physically impossible.

---

## 4. Sequence diagrams

### 4.1 Book appointment and pay online (double-booking prevention)
```mermaid
sequenceDiagram
    autonumber
    actor P as Patient
    participant B as Browser
    participant F as Flask (patient.book / payment)
    participant DB as MySQL
    participant R as Razorpay
    participant N as Email/SMS

    P->>B: Choose slot, visit type, "Pay online"
    B->>F: POST /patient/book/{slot} + CSRF token
    F->>DB: START TRANSACTION
    F->>DB: SELECT … FROM time_slots WHERE id=? FOR UPDATE
    Note over DB: Row locked. A concurrent booking<br/>for the same slot waits here.
    alt taken / past / patient clash
        F->>DB: ROLLBACK
        F-->>B: Redirect with error message
    else free
        F->>DB: UPDATE time_slots SET is_booked=1 WHERE id=? AND is_booked=0
        F->>DB: INSERT appointment (+ video link)
        Note over DB: UNIQUE(active_slot_id)<br/>is the last line of defence
        F->>DB: COMMIT
        F->>N: Booking confirmation (patient), in-app (doctor)
        F-->>B: Redirect /payment/{id}
        B->>F: GET /payment/{id}
        F->>R: Create order (amount from DB)
        R-->>F: order_id
        F-->>B: Checkout page
        B->>R: Pay (UPI / card)
        R-->>B: payment_id + signature
        B->>F: POST /payment/{id}/verify
        F->>F: HMAC-SHA256(order|payment, secret) == signature?
        F->>DB: INSERT payment, UPDATE appointment paid (transaction)
        F->>N: Receipt (+ video link)
        F-->>B: Payment success page
    end
```

### 4.2 Registration with email OTP
```mermaid
sequenceDiagram
    autonumber
    actor V as Visitor
    participant F as Flask (auth)
    participant DB as MySQL
    participant M as SMTP
    V->>F: POST /register (validated form)
    F->>DB: INSERT user (email_verified = 0, password hashed)
    F->>F: code = secrets.randbelow(10^6)
    F->>DB: INSERT otp_codes (hash(code), expires +10 min)
    F->>M: Email code
    F-->>V: Verify page
    V->>F: POST /verify (code)
    F->>DB: Latest unused OTP for email
    alt expired / ≥5 attempts / wrong
        F->>DB: attempts += 1
        F-->>V: Error message
    else valid
        F->>DB: mark OTP used, email_verified = 1
        F-->>V: Logged in, dashboard
    end
```

---

## 5. Activity diagram: booking an appointment
```mermaid
flowchart TD
    A([Start]) --> B[Search & filter doctors]
    B --> C[Open doctor profile]
    C --> D{Free slot in<br/>next 14 days?}
    D -- No --> B
    D -- Yes --> E{Logged in<br/>as patient?}
    E -- No --> F[Login / register + OTP] --> G
    E -- Yes --> G[Confirm page: visit type, reason, payment]
    G --> H[Lock slot row - FOR UPDATE]
    H --> I{Still free & future &<br/>no patient clash?}
    I -- No --> J[Rollback + show error] --> C
    I -- Yes --> K[Book slot + create appointment + commit]
    K --> L[Notify patient & doctor]
    L --> M{Pay online?}
    M -- No --> N[Pay at clinic] --> Q
    M -- Yes --> O[Payment gateway]
    O --> P{Verified?}
    P -- No --> O
    P -- Yes --> Q[Download PDF slip]
    Q --> R([End])
```

## 6. State diagram: appointment
```mermaid
stateDiagram-v2
    [*] --> Booked: book (slot locked)
    Booked --> Booked: reschedule (slot changes)
    Booked --> Booked: pay (payment_status = paid)
    Booked --> Cancelled: patient cancels before start (slot freed, refund if paid)
    Booked --> Completed: doctor marks done or saves prescription
    Completed --> Completed: patient reviews
    Cancelled --> [*]
    Completed --> [*]
```

---

## 7. Data flow diagrams

### Level 0 (context)
```mermaid
flowchart LR
    V([Visitor / Patient]) -- registration, search, bookings, payments, reviews --> S((MediBook<br/>System))
    S -- doctors, slots, confirmations, slips, prescriptions --> V
    D([Doctor]) -- slots, leaves, prescriptions --> S
    S -- schedule, patient history, earnings --> D
    A([Admin]) -- master data, refunds, announcements --> S
    S -- dashboards, reports (Excel/PDF) --> A
    S <-- orders, signatures, refunds --> PG([Razorpay])
    S -- OTPs, confirmations, reminders --> MS([SMTP / SMS])
```

### Level 1
```mermaid
flowchart TB
    P([Patient]); D([Doctor]); A([Admin]); PG([Razorpay]); MS([Email/SMS])
    D1[(users / otp_codes)]; D2[(doctors / departments / leaves)]; D3[(time_slots)]
    D4[(appointments)]; D5[(payments)]; D6[(prescriptions)]; D7[(reviews)]; D8[(notifications / message_log)]

    P --> P1[1.0 Authenticate & verify OTP] <--> D1
    P1 --> MS
    P --> P2[2.0 Search doctors] <--> D2
    P2 <--> D3
    P --> P3[3.0 Book / cancel / reschedule] <--> D3
    P3 <--> D4
    P --> P4[4.0 Pay] <--> D5
    P4 <--> PG
    D --> P5[5.0 Manage slots & leave] <--> D3
    P5 <--> D2
    D --> P6[6.0 Consult & prescribe] <--> D6
    P6 --> D4
    P --> P7[7.0 Review doctor] --> D7
    A --> P8[8.0 Administer master data] <--> D2
    A --> P9[9.0 Reports & exports]
    D4 --> P9
    D5 --> P9
    P3 --> P10[10.0 Notify & remind] --> D8
    P10 --> MS
```

---

## 8. Deployment diagram
```mermaid
flowchart LR
    subgraph Client["Client device"]
        BR[Web browser<br/>Bootstrap 5 · Chart.js · main.js]
    end
    subgraph Server["Application server"]
        FL[Flask app<br/>Python 3.13]
        TH[Reminder thread]
        FS[(static/uploads)]
    end
    subgraph DBS["Database server"]
        MY[(MySQL 8.4<br/>hospital_db)]
    end
    CDN[(CDNs: jsDelivr,<br/>Google Fonts)]
    EXT[Razorpay · SMTP · Twilio ·<br/>Jitsi Meet · Google Maps]
    BR -- HTTPS --> FL
    BR --> CDN
    FL -- TCP 3306 --> MY
    TH --> MY
    FL --> FS
    FL -- HTTPS/SMTP --> EXT
    BR -- iframe / checkout.js / video --> EXT
```
