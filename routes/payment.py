"""
routes/payment.py - Online payment for an appointment.

Two gateways, chosen automatically:
  * Razorpay TEST mode  (RAZORPAY_KEY_ID + RAZORPAY_KEY_SECRET set)
      checkout.js popup -> /verify checks the HMAC signature server-side.
  * Built-in DEMO gateway (no keys) - a realistic test checkout page:
      card 4111 1111 1111 1111 or UPI success@razorpay  -> payment succeeds
      card 4000 0000 0000 0002 or UPI failure@razorpay  -> payment fails
The amount always comes from the database, never from the browser.
"""
import secrets

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for

from db import execute, get_db, query_one
from services import payments as gateway
from services.helpers import format_date, format_time
from services.notify import notify_all_channels
from services.security import login_required

payment_bp = Blueprint("payment", __name__)


def _payable(appt_id):
    """Own, booked, unpaid appointment with fee - else None."""
    return query_one(
        """SELECT a.*, s.slot_date, s.start_time, d.consultation_fee AS amount, du.name AS doctor_name,
                  d.specialization, p.name AS patient_name, p.email, p.phone
           FROM appointments a JOIN time_slots s ON s.id=a.slot_id
           JOIN doctors d ON d.id=a.doctor_id JOIN users du ON du.id=d.user_id JOIN users p ON p.id=a.patient_id
           WHERE a.id=%s AND a.patient_id=%s""", (appt_id, session["user_id"]))


def _mark_paid(a, method, order_id, payment_id):
    """Record a successful payment atomically and send the receipt."""
    db = get_db()
    cur = db.cursor()
    try:
        db.start_transaction()
        cur.execute("SELECT payment_status FROM appointments WHERE id=%s FOR UPDATE", (a["id"],))
        if cur.fetchone()[0] == "paid":          # double submit / refresh
            db.rollback()
            return
        cur.execute("UPDATE payments SET status='failed' WHERE appointment_id=%s AND status='created'", (a["id"],))
        cur.execute("""INSERT INTO payments (appointment_id, amount, method, gateway_order_id, gateway_payment_id, status)
                       VALUES (%s,%s,%s,%s,%s,'paid')""", (a["id"], a["amount"], method, order_id, payment_id))
        cur.execute("UPDATE appointments SET payment_status='paid' WHERE id=%s", (a["id"],))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        cur.close()
    extra = " Your video link is now available in My Appointments." if a["visit_type"] == "video" else ""
    notify_all_channels(
        {"id": session["user_id"], "name": a["patient_name"], "email": a["email"], "phone": a["phone"]},
        "Payment received",
        f"We received ₹{a['amount']:.0f} (ref {payment_id}) for your appointment with {a['doctor_name']} on "
        f"{format_date(a['slot_date'])} at {format_time(a['start_time'])}.{extra}",
        "/patient/appointments")


@payment_bp.route("/<int:appt_id>")
@login_required("patient")
def checkout(appt_id):
    a = _payable(appt_id)
    if not a:
        abort(404)
    if a["status"] != "booked" or a["payment_status"] != "unpaid":
        flash("This appointment does not need payment.", "info")
        return redirect(url_for("patient.appointments"))

    order = None
    if gateway.razorpay_enabled():
        try:
            order = gateway.create_order(a["amount"], f"MB-{appt_id:06d}")
            execute("""INSERT INTO payments (appointment_id, amount, method, gateway_order_id, status)
                       VALUES (%s,%s,'razorpay',%s,'created')""", (appt_id, a["amount"], order["id"]))
        except Exception as exc:
            current_app.logger.warning("Razorpay order failed: %s", exc)
            flash("Online payment is temporarily unavailable. Using the demo gateway.", "warning")
            order = None
    return render_template("payment/checkout.html", a=a, order=order,
                           key_id=current_app.config["RAZORPAY_KEY_ID"])


@payment_bp.route("/<int:appt_id>/verify", methods=["POST"])
@login_required("patient")
def verify(appt_id):
    """Razorpay success handler posts here; we trust only the signature."""
    a = _payable(appt_id)
    order_id = request.form.get("razorpay_order_id", "")
    payment_id = request.form.get("razorpay_payment_id", "")
    signature = request.form.get("razorpay_signature", "")
    known = query_one("SELECT id FROM payments WHERE appointment_id=%s AND gateway_order_id=%s",
                      (appt_id, order_id)) if a else None
    if not known or not gateway.verify_signature(order_id, payment_id, signature):
        flash("Payment verification failed. You have not been charged twice - please try again.", "danger")
        return redirect(url_for("payment.checkout", appt_id=appt_id))
    _mark_paid(a, "razorpay", order_id, payment_id)
    return redirect(url_for("payment.success", appt_id=appt_id))


@payment_bp.route("/<int:appt_id>/demo", methods=["POST"])
@login_required("patient")
def demo_pay(appt_id):
    """Built-in test gateway (used when Razorpay keys are not configured)."""
    a = _payable(appt_id)
    if not a:
        abort(404)
    if a["payment_status"] == "paid":      # double-click / back button: show the receipt, never charge twice
        flash("This appointment is already paid.", "info")
        return redirect(url_for("payment.success", appt_id=appt_id))
    if a["status"] != "booked" or a["payment_status"] != "unpaid":
        flash("This appointment can no longer be paid.", "warning")
        return redirect(url_for("patient.appointments"))
    method = request.form.get("method")
    card = request.form.get("card_number", "").replace(" ", "")
    upi = request.form.get("upi_id", "").strip().lower()
    success = (method == "card" and card == "4111111111111111") or (method == "upi" and upi == "success@razorpay")
    if method == "netbanking":
        success = True
    if not success:
        execute("""INSERT INTO payments (appointment_id, amount, method, gateway_order_id, status)
                   VALUES (%s,%s,'demo',%s,'failed')""", (appt_id, a["amount"], "order_DEMO" + secrets.token_hex(4)))
        flash("Payment failed (test failure). Use card 4111 1111 1111 1111 or UPI success@razorpay.", "danger")
        return redirect(url_for("payment.checkout", appt_id=appt_id))
    _mark_paid(a, "demo", "order_DEMO" + secrets.token_hex(5), "pay_DEMO" + secrets.token_hex(6))
    return redirect(url_for("payment.success", appt_id=appt_id))


@payment_bp.route("/<int:appt_id>/success")
@login_required("patient")
def success(appt_id):
    a = _payable(appt_id)
    if not a or a["payment_status"] != "paid":
        abort(404)
    pay = query_one("SELECT * FROM payments WHERE appointment_id=%s AND status='paid' ORDER BY id DESC LIMIT 1",
                    (appt_id,))
    return render_template("payment/success.html", a=a, pay=pay)
