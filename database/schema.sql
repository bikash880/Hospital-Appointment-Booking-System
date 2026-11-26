-- =====================================================================
--  MediBook - Hospital Appointment Booking System
--  Database script: schema + sample data.  MySQL 8.x (also MariaDB 10.3+)
--
--  Run:   mysql -u root -p < database/schema.sql
--  (re-running DROPS and recreates the database - all data is reset)
--
--  Sample logins (all sample emails use example.com):
--     Admin   : admin@hospital.com     / admin123
--     Doctors : arjun@hospital.com ... / doctor123   (10 doctors)
--     Patients: ravi@example.com  ...  / patient123  (6 patients)
--
--  Sample slots/appointments are generated RELATIVE TO TODAY, so the demo
--  always has 30 days of history (charts, reviews, prescriptions) and a
--  week of free future slots, whenever you run it.
-- =====================================================================

DROP DATABASE IF EXISTS hospital_db;
CREATE DATABASE hospital_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE hospital_db;

-- =====================================================================
-- 1. TABLES
-- =====================================================================

-- All accounts (patient / doctor / admin). Passwords are salted hashes.
CREATE TABLE users (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    email           VARCHAR(120) NOT NULL UNIQUE,
    phone           VARCHAR(15),
    password_hash   VARCHAR(255) NOT NULL,
    role            ENUM('patient','doctor','admin') NOT NULL DEFAULT 'patient',
    is_active       TINYINT(1) NOT NULL DEFAULT 1,
    email_verified  TINYINT(1) NOT NULL DEFAULT 0,     -- set after OTP verification
    gender          ENUM('male','female','other'),
    dob             DATE,
    blood_group     VARCHAR(5),
    address         VARCHAR(255),
    emergency_contact VARCHAR(100),
    photo           VARCHAR(255),                       -- uploaded file name
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- One-time passwords for email verification, OTP login and password reset.
-- Only a hash of the code is stored; codes expire and allow 5 attempts.
CREATE TABLE otp_codes (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    email       VARCHAR(120) NOT NULL,
    purpose     ENUM('verify','login','reset') NOT NULL,
    code_hash   VARCHAR(255) NOT NULL,
    attempts    INT NOT NULL DEFAULT 0,
    expires_at  DATETIME NOT NULL,
    used        TINYINT(1) NOT NULL DEFAULT 0,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_otp_email (email, purpose)
) ENGINE=InnoDB;

CREATE TABLE departments (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    name         VARCHAR(100) NOT NULL UNIQUE,
    description  VARCHAR(255),
    icon         VARCHAR(40) NOT NULL DEFAULT 'hospital'  -- Bootstrap Icons name
) ENGINE=InnoDB;

CREATE TABLE doctors (
    id                INT AUTO_INCREMENT PRIMARY KEY,
    user_id           INT NOT NULL UNIQUE,
    department_id     INT NOT NULL,
    specialization    VARCHAR(100) NOT NULL,
    qualification     VARCHAR(100),
    experience_years  INT NOT NULL DEFAULT 0,
    consultation_fee  DECIMAL(8,2) NOT NULL DEFAULT 0,
    bio               TEXT,
    languages         VARCHAR(120) DEFAULT 'English, Hindi',
    video_consult     TINYINT(1) NOT NULL DEFAULT 1,      -- offers online video visits
    CONSTRAINT fk_doctor_user FOREIGN KEY (user_id)       REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_doctor_dept FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE RESTRICT
) ENGINE=InnoDB;

-- Days a doctor is unavailable; slot generation skips these dates.
CREATE TABLE doctor_leaves (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    doctor_id   INT NOT NULL,
    leave_date  DATE NOT NULL,
    reason      VARCHAR(150),
    CONSTRAINT fk_leave_doctor FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE CASCADE,
    CONSTRAINT uq_leave UNIQUE (doctor_id, leave_date)
) ENGINE=InnoDB;

CREATE TABLE time_slots (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    doctor_id   INT  NOT NULL,
    slot_date   DATE NOT NULL,
    start_time  TIME NOT NULL,
    end_time    TIME NOT NULL,
    is_booked   TINYINT(1) NOT NULL DEFAULT 0,
    CONSTRAINT fk_slot_doctor FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE CASCADE,
    CONSTRAINT uq_doctor_slot UNIQUE (doctor_id, slot_date, start_time),
    CONSTRAINT chk_slot_time  CHECK (end_time > start_time),
    INDEX idx_slot_date (slot_date)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- APPOINTMENTS + the database-level DOUBLE-BOOKING GUARD:
-- active_slot_id = slot_id while the appointment is booked/completed,
-- NULL once cancelled. UNIQUE(active_slot_id) => one active booking per
-- slot, while cancelled rows (NULL) may repeat so freed slots can rebook.
-- ---------------------------------------------------------------------
CREATE TABLE appointments (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    patient_id      INT NOT NULL,
    doctor_id       INT NOT NULL,
    slot_id         INT NOT NULL,
    visit_type      ENUM('clinic','video') NOT NULL DEFAULT 'clinic',
    reason          VARCHAR(255),
    status          ENUM('booked','cancelled','completed') NOT NULL DEFAULT 'booked',
    payment_status  ENUM('unpaid','paid','refunded') NOT NULL DEFAULT 'unpaid',
    video_link      VARCHAR(255),
    reminder_sent   TINYINT(1) NOT NULL DEFAULT 0,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    active_slot_id  INT GENERATED ALWAYS AS (IF(status IN ('booked','completed'), slot_id, NULL)) STORED,
    CONSTRAINT fk_appt_patient FOREIGN KEY (patient_id) REFERENCES users(id)   ON DELETE CASCADE,
    CONSTRAINT fk_appt_doctor  FOREIGN KEY (doctor_id)  REFERENCES doctors(id) ON DELETE CASCADE,
    -- RESTRICT: MySQL forbids CASCADE on a column used by a stored generated column
    CONSTRAINT fk_appt_slot    FOREIGN KEY (slot_id)    REFERENCES time_slots(id) ON DELETE RESTRICT,
    UNIQUE KEY uq_active_slot (active_slot_id),
    INDEX idx_appt_status (status)
) ENGINE=InnoDB;

CREATE TABLE payments (
    id                  INT AUTO_INCREMENT PRIMARY KEY,
    appointment_id      INT NOT NULL,
    amount              DECIMAL(10,2) NOT NULL,
    method              ENUM('razorpay','demo','cash') NOT NULL,
    gateway_order_id    VARCHAR(100),
    gateway_payment_id  VARCHAR(100),
    status              ENUM('created','paid','failed','refunded') NOT NULL DEFAULT 'created',
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_pay_appt FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE,
    INDEX idx_pay_status (status)
) ENGINE=InnoDB;

CREATE TABLE prescriptions (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    appointment_id  INT NOT NULL UNIQUE,                 -- one prescription per visit
    diagnosis       VARCHAR(255) NOT NULL,
    advice          TEXT,
    follow_up_date  DATE,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_rx_appt FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE prescription_items (
    id               INT AUTO_INCREMENT PRIMARY KEY,
    prescription_id  INT NOT NULL,
    medicine         VARCHAR(120) NOT NULL,
    dosage           VARCHAR(60),        -- e.g. 500 mg
    frequency        VARCHAR(60),        -- e.g. 1-0-1
    duration         VARCHAR(60),        -- e.g. 5 days
    instructions     VARCHAR(150),       -- e.g. after food
    CONSTRAINT fk_item_rx FOREIGN KEY (prescription_id) REFERENCES prescriptions(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Patient's own medical history (conditions, allergies, surgeries, medications)
CREATE TABLE medical_history (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    patient_id    INT NOT NULL,
    entry_type    ENUM('condition','allergy','surgery','medication') NOT NULL,
    title         VARCHAR(120) NOT NULL,
    since_date    DATE,
    notes         VARCHAR(255),
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_hist_patient FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- One review per completed appointment; admin can hide (moderate) reviews.
CREATE TABLE reviews (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    appointment_id  INT NOT NULL UNIQUE,
    patient_id      INT NOT NULL,
    doctor_id       INT NOT NULL,
    rating          TINYINT NOT NULL,
    comment         VARCHAR(500),
    is_approved     TINYINT(1) NOT NULL DEFAULT 1,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_rating CHECK (rating BETWEEN 1 AND 5),
    CONSTRAINT fk_rev_appt    FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE,
    CONSTRAINT fk_rev_patient FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_rev_doctor  FOREIGN KEY (doctor_id)  REFERENCES doctors(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- In-app notifications (bell icon in navbar)
CREATE TABLE notifications (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT NOT NULL,
    title       VARCHAR(120) NOT NULL,
    message     VARCHAR(255) NOT NULL,
    link        VARCHAR(255),
    is_read     TINYINT(1) NOT NULL DEFAULT 0,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_notif_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_notif_user (user_id, is_read)
) ENGINE=InnoDB;

CREATE TABLE announcements (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    title       VARCHAR(150) NOT NULL,
    body        VARCHAR(500) NOT NULL,
    audience    ENUM('all','patient','doctor') NOT NULL DEFAULT 'all',
    is_active   TINYINT(1) NOT NULL DEFAULT 1,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE blog_posts (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    title       VARCHAR(180) NOT NULL,
    slug        VARCHAR(200) NOT NULL UNIQUE,
    category    VARCHAR(60) NOT NULL,
    icon        VARCHAR(40) NOT NULL DEFAULT 'journal-medical',
    summary     VARCHAR(300) NOT NULL,
    content     TEXT NOT NULL,                 -- plain text; blank lines = paragraphs
    author_id   INT,
    published   TINYINT(1) NOT NULL DEFAULT 1,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_blog_author FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE contact_messages (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    email       VARCHAR(120) NOT NULL,
    subject     VARCHAR(150) NOT NULL,
    message     TEXT NOT NULL,
    is_read     TINYINT(1) NOT NULL DEFAULT 0,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Outbox of every email/SMS the system sent (or would send in demo mode)
CREATE TABLE message_log (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    channel     ENUM('email','sms') NOT NULL,
    recipient   VARCHAR(120) NOT NULL,
    subject     VARCHAR(180),
    body        TEXT NOT NULL,
    status      ENUM('sent','logged','failed') NOT NULL,   -- logged = demo mode, not sent
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;


-- =====================================================================
-- 2. SAMPLE DATA
-- =====================================================================
SET @admin_pw   = 'pbkdf2:sha256:1000000$pk1qspR3Bgb4gsYl$0c79d55492f099de6d3862c5947a84712f5b33df3dd5cab7e485a5ef20c3f2d1';
SET @doctor_pw  = 'pbkdf2:sha256:260000$FEoPRqLSCTDoJXju$c1562bccf263df0b513f455f093cfae5f36420da3e63b534c78dde9b646dcd11';
SET @patient_pw = 'pbkdf2:sha256:260000$BCx31MrFUvJDN6Uj$9e7d7ba7f6daedc913aa21f485cbcfcbabdba9ae77046659215dd311082a1a42';

INSERT INTO departments (id, name, description, icon) VALUES
(1, 'Cardiology',       'Diagnosis and treatment of heart and blood-vessel conditions.', 'heart-pulse'),
(2, 'Orthopedics',      'Bones, joints, ligaments, sports injuries and joint replacement.', 'universal-access'),
(3, 'Pediatrics',       'Complete medical care for infants, children and adolescents.', 'balloon-heart'),
(4, 'Dermatology',      'Skin, hair and nail disorders, allergies and cosmetic care.', 'droplet-half'),
(5, 'Neurology',        'Brain, spine and nervous-system disorders, headaches and epilepsy.', 'lightning-charge'),
(6, 'General Medicine', 'Primary care, fevers, infections, diabetes and blood pressure.', 'clipboard2-pulse'),
(7, 'Gynecology',       'Women''s health, pregnancy care and reproductive medicine.', 'gender-female'),
(8, 'ENT',              'Ear, nose and throat conditions, hearing and sinus care.', 'ear');

-- id 1 = admin, 2-11 = doctors, 12-17 = patients
INSERT INTO users (id, name, email, phone, password_hash, role, email_verified, gender, dob, blood_group, address) VALUES
(1,  'System Admin',     'admin@hospital.com',  '9000000000', @admin_pw,   'admin',   1, NULL, NULL, NULL, NULL),
(2,  'Dr. Arjun Mehta',  'arjun@hospital.com',  '9876500001', @doctor_pw,  'doctor',  1, 'male',   NULL, NULL, NULL),
(3,  'Dr. Neha Kapoor',  'neha@hospital.com',   '9876500002', @doctor_pw,  'doctor',  1, 'female', NULL, NULL, NULL),
(4,  'Dr. Priya Sharma', 'priya@hospital.com',  '9876500003', @doctor_pw,  'doctor',  1, 'female', NULL, NULL, NULL),
(5,  'Dr. Rahul Verma',  'rahul@hospital.com',  '9876500004', @doctor_pw,  'doctor',  1, 'male',   NULL, NULL, NULL),
(6,  'Dr. Kavya Reddy',  'kavya@hospital.com',  '9876500005', @doctor_pw,  'doctor',  1, 'female', NULL, NULL, NULL),
(7,  'Dr. Ananya Iyer',  'ananya@hospital.com', '9876500006', @doctor_pw,  'doctor',  1, 'female', NULL, NULL, NULL),
(8,  'Dr. Vikram Singh', 'vikram@hospital.com', '9876500007', @doctor_pw,  'doctor',  1, 'male',   NULL, NULL, NULL),
(9,  'Dr. Sameer Khan',  'sameer@hospital.com', '9876500008', @doctor_pw,  'doctor',  1, 'male',   NULL, NULL, NULL),
(10, 'Dr. Meera Nair',   'meera@hospital.com',  '9876500009', @doctor_pw,  'doctor',  1, 'female', NULL, NULL, NULL),
(11, 'Dr. Rohan Das',    'rohan@hospital.com',  '9876500010', @doctor_pw,  'doctor',  1, 'male',   NULL, NULL, NULL),
(12, 'Ravi Kumar',       'ravi@example.com',    '9123456780', @patient_pw, 'patient', 1, 'male',   '1990-04-12', 'B+',  '12 MG Road, Hyderabad'),
(13, 'Anita Rao',        'anita@example.com',   '9123456781', @patient_pw, 'patient', 1, 'female', '1985-09-23', 'O+',  '45 Park Street, Chennai'),
(14, 'Suresh Patel',     'suresh@example.com',  '9123456782', @patient_pw, 'patient', 1, 'male',   '1972-01-30', 'A+',  '7 Lake View, Bengaluru'),
(15, 'Fatima Sheikh',    'fatima@example.com',  '9123456783', @patient_pw, 'patient', 1, 'female', '1998-06-15', 'AB+', '22 Gandhi Nagar, Pune'),
(16, 'John Mathew',      'john@example.com',    '9123456784', @patient_pw, 'patient', 1, 'male',   '2001-11-02', 'O-',  '3 Church Road, Kochi'),
(17, 'Pooja Gupta',      'pooja@example.com',   '9123456785', @patient_pw, 'patient', 1, 'female', '1994-03-08', 'B-',  '90 Ring Road, Delhi');

INSERT INTO doctors (id, user_id, department_id, specialization, qualification, experience_years, consultation_fee, bio, languages, video_consult) VALUES
(1,  2, 1, 'Interventional Cardiologist', 'MBBS, MD, DM (Cardiology)', 12, 800,  'Specialist in angioplasty and preventive cardiology with over a decade of experience treating complex heart disease.', 'English, Hindi, Telugu', 1),
(2,  3, 1, 'Clinical Cardiologist',       'MBBS, MD (Medicine)',        8, 700,  'Focuses on hypertension, heart-failure management and cardiac rehabilitation.', 'English, Hindi', 1),
(3,  4, 2, 'Joint Replacement Surgeon',   'MBBS, MS (Ortho)',           9, 700,  'Performs knee and hip replacements and arthroscopic surgery.', 'English, Hindi, Telugu', 0),
(4,  5, 2, 'Sports Medicine Specialist',  'MBBS, D.Ortho',              6, 600,  'Treats sports injuries, ligament tears and chronic back pain.', 'English, Telugu', 1),
(5,  6, 3, 'Pediatrician',                'MBBS, MD (Pediatrics)',      7, 500,  'Child health, vaccinations, growth monitoring and newborn care.', 'English, Telugu, Tamil', 1),
(6,  7, 4, 'Dermatologist',               'MBBS, MD (Dermatology)',     5, 600,  'Acne, eczema, psoriasis, hair loss and skin allergy treatment.', 'English, Tamil', 1),
(7,  8, 5, 'Neurologist',                 'MBBS, MD, DM (Neurology)',  15, 1000, 'Expert in stroke, epilepsy, migraine and movement disorders.', 'English, Hindi, Punjabi', 1),
(8,  9, 6, 'General Physician',           'MBBS, MD (Medicine)',        5, 300,  'Fever, infections, diabetes and lifestyle-disease management.', 'English, Hindi, Urdu', 1),
(9, 10, 7, 'Obstetrician & Gynecologist', 'MBBS, MS (OBG)',            11, 750,  'Pregnancy care, PCOS, infertility and minimally invasive surgery.', 'English, Malayalam', 1),
(10,11, 8, 'ENT Surgeon',                 'MBBS, MS (ENT)',             4, 450,  'Sinusitis, tonsillitis, hearing loss and endoscopic sinus surgery.', 'English, Bengali, Hindi', 0);

-- ---------- Helper number table (dropped at the end) -----------------
CREATE TABLE tmp_digits (d INT PRIMARY KEY);
INSERT INTO tmp_digits VALUES (0),(1),(2),(3),(4),(5),(6),(7),(8),(9);

-- Time slots: every doctor, from 30 days ago to 7 days ahead (no Sundays),
-- eight 30-minute slots 09:00-13:00 each day.
INSERT INTO time_slots (doctor_id, slot_date, start_time, end_time)
SELECT doc.id,
       CURDATE() + INTERVAL (t.d * 10 + u.d - 30) DAY,
       ADDTIME('09:00:00', SEC_TO_TIME(s.d * 1800)),
       ADDTIME('09:30:00', SEC_TO_TIME(s.d * 1800))
FROM doctors doc
CROSS JOIN tmp_digits t
CROSS JOIN tmp_digits u
CROSS JOIN tmp_digits s
WHERE t.d * 10 + u.d <= 37                 -- day offsets -30 .. +7
  AND s.d < 8                               -- 8 slots per day
  AND DAYOFWEEK(CURDATE() + INTERVAL (t.d * 10 + u.d - 30) DAY) <> 1;   -- skip Sunday

-- Leave day for Dr. Arjun 5 days from now (and remove that day's slots)
INSERT INTO doctor_leaves (doctor_id, leave_date, reason) VALUES (1, CURDATE() + INTERVAL 5 DAY, 'Medical conference');
DELETE FROM time_slots WHERE doctor_id = 1 AND slot_date = CURDATE() + INTERVAL 5 DAY;

-- Past appointments (completed) on roughly 1 in 4 past slots
INSERT INTO appointments (patient_id, doctor_id, slot_id, visit_type, reason, status, payment_status, created_at)
SELECT 12 + MOD(s.id DIV 4, 6), s.doctor_id, s.id,   -- DIV 4 spreads visits over all 6 patients
       IF(MOD(s.id, 3) = 0, 'video', 'clinic'),
       ELT(1 + MOD(s.id, 6), 'Routine check-up', 'Follow-up visit', 'Persistent headache',
                             'Fever and cold', 'Joint pain', 'Skin rash'),
       'completed', 'paid',
       TIMESTAMP(s.slot_date, s.start_time) - INTERVAL 2 DAY
FROM time_slots s
WHERE s.slot_date < CURDATE() AND MOD(s.id, 4) = 0;

-- A few past cancellations
INSERT INTO appointments (patient_id, doctor_id, slot_id, visit_type, reason, status, payment_status, created_at)
SELECT 12 + MOD(s.id + 1, 6), s.doctor_id, s.id, 'clinic', 'Consultation', 'cancelled', 'unpaid',
       TIMESTAMP(s.slot_date, s.start_time) - INTERVAL 3 DAY
FROM time_slots s
WHERE s.slot_date < CURDATE() AND MOD(s.id, 4) = 1 AND MOD(s.id, 9) = 0;

-- Today's and upcoming booked appointments (1 in 3 of today's slots, 1 in 7 after)
INSERT INTO appointments (patient_id, doctor_id, slot_id, visit_type, reason, status, payment_status)
SELECT 12 + MOD(s.id, 6), s.doctor_id, s.id,
       IF(MOD(s.id, 2) = 0, 'video', 'clinic'),
       ELT(1 + MOD(s.id, 4), 'Chest discomfort', 'Back pain', 'Child vaccination', 'Allergy consultation'),
       'booked', IF(MOD(s.id, 5) = 0, 'unpaid', 'paid')
FROM time_slots s
WHERE s.slot_date >= CURDATE() AND MOD(s.id, IF(s.slot_date = CURDATE(), 3, 7)) = 0;

-- Video links for video visits (Jitsi Meet rooms need no API key)
UPDATE appointments
SET video_link = CONCAT('https://meet.jit.si/MediBook-', id, '-', LEFT(MD5(CONCAT('medibook', id)), 10))
WHERE visit_type = 'video';

-- Mark the slots of active appointments as booked
UPDATE time_slots s JOIN appointments a ON a.slot_id = s.id
SET s.is_booked = 1 WHERE a.status IN ('booked','completed');

-- Payments for every paid appointment
INSERT INTO payments (appointment_id, amount, method, gateway_order_id, gateway_payment_id, status, created_at)
SELECT a.id, d.consultation_fee,
       ELT(1 + MOD(a.id, 3), 'razorpay', 'demo', 'cash'),
       CONCAT('order_DEMO', a.id), CONCAT('pay_DEMO', a.id), 'paid',
       a.created_at
FROM appointments a JOIN doctors d ON d.id = a.doctor_id
WHERE a.payment_status = 'paid';

-- Prescriptions for completed visits
INSERT INTO prescriptions (appointment_id, diagnosis, advice, follow_up_date, created_at)
SELECT a.id,
       ELT(1 + MOD(a.id, 6), 'Hypertension (Stage 1)', 'Viral fever', 'Migraine', 'Lumbar strain',
                             'Allergic dermatitis', 'Upper respiratory infection'),
       ELT(1 + MOD(a.id, 3), 'Drink plenty of water and take adequate rest.',
                             'Reduce salt intake; walk 30 minutes daily.',
                             'Avoid known allergens; follow up if symptoms persist.'),
       s.slot_date + INTERVAL 14 DAY,
       TIMESTAMP(s.slot_date, s.end_time)
FROM appointments a JOIN time_slots s ON s.id = a.slot_id
WHERE a.status = 'completed';

INSERT INTO prescription_items (prescription_id, medicine, dosage, frequency, duration, instructions)
SELECT p.id, ELT(1 + MOD(p.id, 5), 'Paracetamol', 'Amlodipine', 'Cetirizine', 'Ibuprofen', 'Azithromycin'),
       ELT(1 + MOD(p.id, 5), '650 mg', '5 mg', '10 mg', '400 mg', '500 mg'),
       ELT(1 + MOD(p.id, 3), '1-0-1', '1-0-0', '0-0-1'),
       ELT(1 + MOD(p.id, 3), '5 days', '30 days', '3 days'),
       'After food'
FROM prescriptions p;

INSERT INTO prescription_items (prescription_id, medicine, dosage, frequency, duration, instructions)
SELECT p.id, ELT(1 + MOD(p.id, 3), 'Pantoprazole', 'Vitamin D3', 'ORS sachet'),
       ELT(1 + MOD(p.id, 3), '40 mg', '60000 IU', '1 sachet'),
       ELT(1 + MOD(p.id, 3), '1-0-0', 'Once a week', '1-1-1'),
       ELT(1 + MOD(p.id, 3), '5 days', '8 weeks', '2 days'),
       ELT(1 + MOD(p.id, 3), 'Before breakfast', 'With milk', 'Dissolve in 1 L water')
FROM prescriptions p WHERE MOD(p.id, 2) = 0;

-- Reviews on about half of the completed visits
INSERT INTO reviews (appointment_id, patient_id, doctor_id, rating, comment, created_at)
SELECT a.id, a.patient_id, a.doctor_id,
       5 - MOD(DAYOFMONTH(s.slot_date) + a.patient_id, 2 + MOD(a.doctor_id, 3)),  -- averages differ per doctor
       ELT(1 + MOD(a.id + DAYOFMONTH(s.slot_date), 6),
           'Very patient and explained everything clearly. Highly recommended!',
           'Booking was quick and the doctor was right on time.',
           'Good consultation, the treatment worked within a few days.',
           'The video consultation was smooth and saved me a trip.',
           'Friendly staff and a caring doctor. Felt well looked after.',
           'Thorough check-up and practical advice. Will visit again.'),
       TIMESTAMP(s.slot_date, s.end_time) + INTERVAL 5 HOUR
FROM appointments a JOIN time_slots s ON s.id = a.slot_id
WHERE a.status = 'completed' AND MOD(a.id DIV 6, 2) = 0;   -- about half of each patient's visits

INSERT INTO medical_history (patient_id, entry_type, title, since_date, notes) VALUES
(12, 'condition',  'Type 2 Diabetes',     '2019-05-01', 'Controlled with diet and metformin'),
(12, 'allergy',    'Penicillin',          NULL,         'Skin rash on exposure'),
(12, 'surgery',    'Appendectomy',        '2012-08-14', 'Laparoscopic, no complications'),
(12, 'medication', 'Metformin 500 mg',    '2019-05-01', 'Twice daily after meals'),
(13, 'condition',  'Hypothyroidism',      '2016-02-10', 'On thyroxine 50 mcg'),
(14, 'condition',  'Hypertension',        '2015-07-20', 'BP monitored weekly');

INSERT INTO notifications (user_id, title, message, link) VALUES
(12, 'Welcome to MediBook', 'Your account is ready. Book your first appointment in seconds.', '/doctors'),
(12, 'Health tip',          'New blog post: 10 habits for a healthy heart.',                 '/blog/10-habits-for-a-healthy-heart');

INSERT INTO announcements (title, body, audience) VALUES
('Free Heart Check-up Camp', 'Free ECG and BP screening every Saturday this month, 9 AM - 1 PM at the Cardiology OPD.', 'all'),
('Video consultations now available', 'Most of our specialists now offer secure online video visits. Choose "Video" while booking.', 'patient'),
('Department meeting', 'Monthly clinical review meeting on the last Friday at 4 PM in Conference Room 2.', 'doctor');

INSERT INTO blog_posts (title, slug, category, icon, summary, content, author_id) VALUES
('10 Habits for a Healthy Heart', '10-habits-for-a-healthy-heart', 'Cardiology', 'heart-pulse',
 'Small daily choices - from your plate to your sleep - make a big difference to your heart.',
 'Heart disease is one of the leading causes of death worldwide, yet most risk factors are within our control.\n\n1. Walk at least 30 minutes a day. 2. Cut down on salt and processed food. 3. Eat more fruit, vegetables and whole grains. 4. Quit smoking completely. 5. Limit alcohol. 6. Sleep 7-8 hours. 7. Manage stress with breathing exercises or yoga. 8. Keep your weight in a healthy range. 9. Check your blood pressure, sugar and cholesterol regularly. 10. Know the warning signs: chest pain, breathlessness and sweating need emergency care.\n\nIf you have a family history of heart disease, book a preventive cardiology check-up once a year.', 2),
('When Should You Take Your Child to a Pediatrician?', 'when-to-see-a-pediatrician', 'Pediatrics', 'balloon-heart',
 'Fever, rashes and coughs are common in kids. Here is when a doctor visit is needed.',
 'Most childhood illnesses are mild, but some signs need prompt medical attention.\n\nSee a doctor if your child has a fever above 102 F for more than two days, refuses to drink fluids, has fewer wet diapers, is unusually drowsy, or has difficulty breathing.\n\nRegular well-baby visits also keep vaccinations on schedule and track growth and development milestones.', 6),
('Managing Migraine: Triggers and Treatment', 'managing-migraine', 'Neurology', 'lightning-charge',
 'Learn to identify your migraine triggers and the treatments that actually help.',
 'Migraine is more than a headache - it can bring nausea, light sensitivity and visual aura.\n\nCommon triggers include skipped meals, poor sleep, stress, bright lights and certain foods. Keeping a headache diary helps you spot your personal triggers.\n\nTreatment combines lifestyle changes, pain relief during attacks and, for frequent migraines, preventive medicines prescribed by a neurologist.', 8),
('Monsoon Skin Care Tips', 'monsoon-skin-care', 'Dermatology', 'droplet-half',
 'Humidity brings fungal infections and acne. Keep your skin healthy this season.',
 'High humidity makes skin oily and encourages fungal infections.\n\nWash your face twice daily with a gentle cleanser, keep skin folds dry, wear breathable cotton clothes and do not skip sunscreen even on cloudy days.\n\nSee a dermatologist for itchy rashes that do not improve within a week.', 7),
('Back Pain at Work: Simple Fixes', 'back-pain-at-work', 'Orthopedics', 'universal-access',
 'Long hours at a desk strain your spine. These ergonomic tips can help.',
 'Sitting for long periods is a major cause of lower back pain.\n\nKeep your screen at eye level, feet flat on the floor and back supported. Stand up and stretch every 30-45 minutes.\n\nCore-strengthening exercises reduce recurrence. Pain that spreads to the legs or causes numbness should be checked by an orthopedic specialist.', 5),
('Diabetes: Know Your Numbers', 'diabetes-know-your-numbers', 'General Medicine', 'clipboard2-pulse',
 'Fasting sugar, HbA1c and blood pressure - what the numbers mean and why they matter.',
 'Diabetes often has no symptoms in the early stages, which is why regular testing matters.\n\nA fasting blood sugar of 126 mg/dL or higher, or an HbA1c of 6.5% or higher, suggests diabetes. Between 100-125 mg/dL is pre-diabetes - a warning sign you can reverse with diet and exercise.\n\nPeople with diabetes should also check blood pressure, cholesterol, kidneys and eyes every year.', 9);

INSERT INTO contact_messages (name, email, subject, message) VALUES
('Kiran Babu', 'kiran@example.com', 'Insurance query', 'Do you accept cashless insurance for in-clinic consultations?');

DROP TABLE tmp_digits;
