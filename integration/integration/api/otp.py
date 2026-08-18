import hashlib
import secrets

import frappe
from frappe.utils import add_to_date, now_datetime

OTP_LENGTH = 6
OTP_VALIDITY_MINUTES = 5
MAX_OTP_ATTEMPTS = 5


def generate_otp():
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(otp):
    return hashlib.sha256(otp.encode("utf-8")).hexdigest()


def generate_payment_otp(payment_request):
    if payment_request.otp_status == "Verified":
        frappe.throw("OTP has already been verified for this payment.")

    if payment_request.payment_status not in ["Initiated", "OTP Pending"]:
        frappe.throw("OTP cannot be generated for the current payment status.")

    otp = generate_otp()

    payment_request.otp_hash = hash_otp(otp)
    payment_request.otp_attempts = 0
    payment_request.otp_used = 0
    payment_request.otp_status = "Pending"
    payment_request.otp_generated_at = now_datetime()
    payment_request.otp_expires_at = add_to_date(
        now_datetime(),
        minutes=OTP_VALIDITY_MINUTES,
    )
    payment_request.payment_status = "OTP Pending"

    payment_request.save(ignore_permissions=True)

    print(otp)

    return otp


def validate_payment_otp(payment_request, entered_otp):
    if payment_request.otp_status == "Verified":
        frappe.throw("OTP has already been used.")

    if payment_request.otp_status == "Failed":
        frappe.throw("OTP validation has been locked.")

    if payment_request.otp_status == "Expired":
        frappe.throw("OTP has expired.")

    if payment_request.otp_used:
        frappe.throw("OTP has already been used.")

    if payment_request.otp_attempts >= MAX_OTP_ATTEMPTS:
        payment_request.otp_status = "Failed"
        payment_request.payment_status = "Rejected"
        payment_request.save(ignore_permissions=True)

        frappe.throw("Maximum OTP attempts exceeded.")

    if not payment_request.otp_expires_at:
        frappe.throw("OTP expiry information is missing.")

    if now_datetime() > payment_request.otp_expires_at:
        payment_request.otp_status = "Expired"
        payment_request.payment_status = "Rejected"
        payment_request.save(ignore_permissions=True)

        frappe.throw("OTP has expired.")

    if not entered_otp or not entered_otp.isdigit() or len(entered_otp) != 6:
        payment_request.otp_attempts += 1

        if payment_request.otp_attempts >= MAX_OTP_ATTEMPTS:
            payment_request.otp_status = "Failed"
            payment_request.payment_status = "Rejected"

        payment_request.save(ignore_permissions=True)

        frappe.throw("Invalid OTP.")

    entered_hash = hash_otp(entered_otp)

    if entered_hash != payment_request.otp_hash:
        payment_request.otp_attempts += 1

        if payment_request.otp_attempts >= MAX_OTP_ATTEMPTS:
            payment_request.otp_status = "Failed"
            payment_request.payment_status = "Rejected"

        payment_request.save(ignore_permissions=True)

        frappe.throw("Invalid OTP.")

    payment_request.otp_status = "Verified"
    payment_request.otp_used = 1
    payment_request.otp_verified_at = now_datetime()
    payment_request.payment_status = "OTP Verified"

    payment_request.save(ignore_permissions=True)

    return True