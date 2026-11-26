"""
services/payments.py - Razorpay (TEST mode) integration.

Flow when RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET are set:
  1. Server creates an order        POST https://api.razorpay.com/v1/orders
  2. Browser opens Razorpay Checkout (checkout.js) with that order id
  3. Razorpay returns payment_id + signature to our JS handler
  4. Server verifies HMAC-SHA256(order_id|payment_id, key_secret) == signature
     -> only then is the appointment marked paid (the browser is never trusted).

Without keys the app uses its built-in DEMO gateway (see routes/payment.py),
so the full flow can be demonstrated offline.
"""
import hashlib
import hmac

import requests
from flask import current_app

API = "https://api.razorpay.com/v1"


def razorpay_enabled():
    c = current_app.config
    return bool(c["RAZORPAY_KEY_ID"] and c["RAZORPAY_KEY_SECRET"])


def _auth():
    c = current_app.config
    return (c["RAZORPAY_KEY_ID"], c["RAZORPAY_KEY_SECRET"])


def create_order(amount_rupees, receipt):
    """Create a Razorpay order. Amount is sent in paise. Returns the order dict."""
    r = requests.post(
        f"{API}/orders",
        json={"amount": int(round(float(amount_rupees) * 100)), "currency": "INR", "receipt": receipt},
        auth=_auth(), timeout=15,
    )
    r.raise_for_status()
    return r.json()


def verify_signature(order_id, payment_id, signature):
    """True only if the signature was produced with our secret key."""
    secret = current_app.config["RAZORPAY_KEY_SECRET"].encode()
    expected = hmac.new(secret, f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def refund(payment_id):
    """Full refund of a captured Razorpay payment. Returns True on success."""
    try:
        r = requests.post(f"{API}/payments/{payment_id}/refund", json={}, auth=_auth(), timeout=15)
        return r.ok
    except requests.RequestException:
        return False
