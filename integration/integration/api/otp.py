import hashlib
import secrets

import frappe
from frappe.utils import add_to_date, get_datetime, now_datetime

OTP_LENGTH = 6
OTP_VALIDITY_MINUTES = 5
MAX_OTP_ATTEMPTS = 5


def generate_otp():
    return f"{secrets.randbelow(1_000_000):0{OTP_LENGTH}d}"


def hash_otp(otp):
    return hashlib.sha256(otp.encode("utf-8")).hexdigest()


def generate_payment_otp(payment_request):
    if payment_request.otp_status == "Verified":
        frappe.throw("OTP has already been verified for this payment.")

    if payment_request.payment_status != "Initiated":
        frappe.throw("OTP cannot be generated for the current payment status.")

    otp = generate_otp()
    current_time = now_datetime()

    payment_request.otp_hash = hash_otp(otp)
    payment_request.otp_attempts = 0
    payment_request.otp_used = 0
    payment_request.otp_status = "Pending"
    payment_request.otp_generated_at = current_time
    payment_request.otp_expires_at = add_to_date(
        current_time,
        minutes=OTP_VALIDITY_MINUTES,
    )
    payment_request.payment_status = "Initiated"

    payment_request.save(ignore_permissions=True)

    frappe.logger().info(f"OTP generated for payment request {payment_request.name}")

    print(otp)
    return otp


def validate_payment_otp(payment_request, entered_otp):
    payment_request_name = payment_request.name

    locked_name = frappe.db.sql(
        """
        SELECT name
        FROM `tabBank Payment Request`
        WHERE name = %s
        FOR UPDATE
        """,
        payment_request_name,
    )

    if not locked_name:
        frappe.throw("Payment request was not found.")

    payment_request.reload()

    if payment_request.otp_status == "Verified":
        frappe.throw("OTP has already been used.")

    if payment_request.otp_status == "Failed":
        frappe.throw("OTP validation has been locked.")

    if payment_request.otp_status == "Expired":
        frappe.throw("OTP has expired.")

    if payment_request.otp_used:
        frappe.throw("OTP has already been used.")

    if payment_request.payment_status != "Initiated":
        frappe.throw("Payment is not available for OTP verification.")

    if payment_request.otp_attempts >= MAX_OTP_ATTEMPTS:
        payment_request.otp_status = "Failed"
        payment_request.payment_status = "Rejected"
        payment_request.save(ignore_permissions=True)
        frappe.throw("Maximum OTP attempts exceeded.")

    if not payment_request.otp_expires_at:
        frappe.throw("OTP expiry information is missing.")

    current_time = now_datetime()
    expiry_time = get_datetime(payment_request.otp_expires_at)

    if current_time >= expiry_time:
        payment_request.otp_status = "Expired"
        payment_request.payment_status = "Expired"
        payment_request.save(ignore_permissions=True)
        frappe.throw("OTP has expired.")

    entered_otp = str(entered_otp or "").strip()

    if (
        not entered_otp
        or not entered_otp.isdigit()
        or len(entered_otp) != OTP_LENGTH
    ):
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

    current_time = now_datetime()

    if current_time >= get_datetime(payment_request.otp_expires_at):
        payment_request.otp_status = "Expired"
        payment_request.payment_status = "Expired"
        payment_request.save(ignore_permissions=True)
        frappe.throw("OTP has expired.")

    payment_request.otp_status = "Verified"
    payment_request.otp_used = 1
    payment_request.otp_verified_at = current_time
    payment_request.payment_status = "Initiated"
    payment_request.save(ignore_permissions=True)

    frappe.logger().info(f"OTP verified for payment request {payment_request.name}")

    return True