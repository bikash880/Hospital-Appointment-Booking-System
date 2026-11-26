"""
services/doctors.py - Shared doctor queries (used by the public site, the
patient module and the chatbot) so rating / availability logic lives in
exactly one place.
"""
from db import query_all, query_one

# Average rating comes only from reviews the admin has not hidden.
_BASE = """
    SELECT d.id, d.user_id, d.department_id, d.specialization, d.qualification, d.experience_years,
           d.consultation_fee, d.bio, d.languages, d.video_consult,
           u.name, u.email, u.phone, u.gender, u.photo, u.is_active,
           dep.name AS department, dep.icon AS dep_icon,
           COALESCE(r.avg_rating, 0)  AS rating,
           COALESCE(r.review_count, 0) AS review_count,
           (SELECT COUNT(*) FROM time_slots s
             WHERE s.doctor_id = d.id AND s.is_booked = 0
               AND TIMESTAMP(s.slot_date, s.start_time) > NOW())          AS free_slots,
           (SELECT MIN(TIMESTAMP(s.slot_date, s.start_time)) FROM time_slots s
             WHERE s.doctor_id = d.id AND s.is_booked = 0
               AND TIMESTAMP(s.slot_date, s.start_time) > NOW())          AS next_available
    FROM doctors d
    JOIN users u         ON u.id = d.user_id
    JOIN departments dep ON dep.id = d.department_id
    LEFT JOIN (SELECT doctor_id, AVG(rating) AS avg_rating, COUNT(*) AS review_count
               FROM reviews WHERE is_approved = 1 GROUP BY doctor_id) r ON r.doctor_id = d.id
"""

SORTS = {
    "rating": "rating DESC, review_count DESC",
    "fee_low": "d.consultation_fee ASC",
    "fee_high": "d.consultation_fee DESC",
    "experience": "d.experience_years DESC",
    "available": "next_available IS NULL, next_available ASC",
    "name": "u.name ASC",
}


def search_doctors(f):
    """Filter dict keys (all optional): q, department, max_fee, min_rating,
    availability ('today' | 'week' | 'YYYY-MM-DD'), visit ('video'), sort."""
    where, params = ["u.is_active = 1"], []
    if f.get("q"):
        where.append("(u.name LIKE %s OR d.specialization LIKE %s OR dep.name LIKE %s)")
        params += [f"%{f['q']}%"] * 3
    if str(f.get("department", "")).isdigit():
        where.append("d.department_id = %s")
        params.append(int(f["department"]))
    try:
        if f.get("max_fee"):
            where.append("d.consultation_fee <= %s")
            params.append(float(f["max_fee"]))
    except ValueError:
        pass
    try:
        if f.get("min_rating"):
            where.append("COALESCE(r.avg_rating, 0) >= %s")
            params.append(float(f["min_rating"]))
    except ValueError:
        pass
    if f.get("visit") == "video":
        where.append("d.video_consult = 1")

    # Availability = at least one free future slot in the chosen window
    avail = f.get("availability")
    free_slot = ("EXISTS (SELECT 1 FROM time_slots s WHERE s.doctor_id = d.id AND s.is_booked = 0 "
                 "AND TIMESTAMP(s.slot_date, s.start_time) > NOW() AND {cond})")
    if avail == "today":
        where.append(free_slot.format(cond="s.slot_date = CURDATE()"))
    elif avail == "week":
        where.append(free_slot.format(cond="s.slot_date <= CURDATE() + INTERVAL 7 DAY"))
    elif avail and len(avail) == 10:
        where.append(free_slot.format(cond="s.slot_date = %s"))
        params.append(avail)

    order = SORTS.get(f.get("sort"), SORTS["rating"])
    return query_all(_BASE + " WHERE " + " AND ".join(where) + f" ORDER BY {order}", tuple(params))


def top_doctors(limit=6):
    return query_all(_BASE + " WHERE u.is_active = 1 ORDER BY rating DESC, review_count DESC LIMIT %s", (limit,))


def get_doctor(doctor_id, active_only=True):
    sql = _BASE + " WHERE d.id = %s" + (" AND u.is_active = 1" if active_only else "")
    return query_one(sql, (doctor_id,))


def free_slots(doctor_id, days=14):
    """Bookable future slots for the next `days` days."""
    return query_all(
        """SELECT id, slot_date, start_time, end_time FROM time_slots
           WHERE doctor_id = %s AND is_booked = 0
             AND TIMESTAMP(slot_date, start_time) > NOW()
             AND slot_date <= CURDATE() + INTERVAL %s DAY
           ORDER BY slot_date, start_time""",
        (doctor_id, days),
    )
