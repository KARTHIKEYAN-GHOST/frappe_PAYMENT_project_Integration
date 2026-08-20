import frappe

from integration.integration.api.otp import (
    generate_payment_otp,
    validate_payment_otp,
)


def build_payment_response(payment_request):
    return {
        "success": True,
        "request_id": payment_request.request_id,
        "erp_site": payment_request.erp_site,
        "erp_doctype": payment_request.erp_doctype,
        "erp_document_name": payment_request.erp_document_name,
        "amount": payment_request.amount,
        "currency": payment_request.currency,
        "source_account": payment_request.source_account,
        "beneficiary_account": payment_request.beneficiary_account,
        "mode_of_payment": payment_request.mode_of_payment,
        "otp_status": payment_request.otp_status,
        "otp_verified_at": payment_request.otp_verified_at,
        "otp_expires_at": payment_request.otp_expires_at,
        "payment_status": payment_request.payment_status,
        "bank_request_id": payment_request.bank_request_id,
        "bank_transaction_id": payment_request.bank_transaction_id,
        "bank_response_code": payment_request.bank_response_code,
        "bank_response_message": payment_request.bank_response_message,
        "processed_at": payment_request.processed_at,
        "response_timestamp": payment_request.response_timestamp,
    }


@frappe.whitelist()
def create_payment_request(request_id, erp_site, erp_doctype, erp_document_name, amount, currency, source_account, beneficiary_account, mode_of_payment):
    if not request_id:
        frappe.throw("Request ID is required.")

    if not erp_site:
        frappe.throw("ERP site is required.")

    if not erp_doctype:
        frappe.throw("ERP doctype is required.")

    if not erp_document_name:
        frappe.throw("ERP document name is required.")

    if amount is None or amount == "":
        frappe.throw("Payment amount is required.")

    try:
        amount = float(amount)
    except (TypeError, ValueError):
        frappe.throw("Payment amount must be a valid number.")

    if amount <= 0:
        frappe.throw("Payment amount must be greater than zero.")

    if not currency:
        frappe.throw("Currency is required.")

    if not source_account:
        frappe.throw("Source account is required.")

    if not beneficiary_account:
        frappe.throw("Beneficiary account is required.")

    if not mode_of_payment:
        frappe.throw("Mode of payment is required.")

    if frappe.db.exists("Bank Payment Request", request_id):
        frappe.throw(f"Payment request {request_id} already exists.")

    payment_request = frappe.get_doc({
        "doctype": "Bank Payment Request",
        "request_id": request_id,
        "erp_site": erp_site,
        "erp_doctype": erp_doctype,
        "erp_document_name": erp_document_name,
        "amount": amount,
        "currency": currency,
        "source_account": source_account,
        "beneficiary_account": beneficiary_account,
        "mode_of_payment": mode_of_payment,
        "otp_status": "Pending",
        "payment_status": "Initiated",
    })

    payment_request.insert(ignore_permissions=True)
    otp = generate_payment_otp(payment_request)

    return {
        **build_payment_response(payment_request),
        "otp": otp,
    }


@frappe.whitelist()
def generate_otp(payment_request):
    if not payment_request:
        frappe.throw("Payment request is required.")

    doc = frappe.get_doc("Bank Payment Request", payment_request)
    otp = generate_payment_otp(doc)

    return {
        **build_payment_response(doc),
        "otp": otp,
    }


@frappe.whitelist()
def validate_otp(payment_request, otp):
    if not payment_request:
        frappe.throw("Payment request is required.")

    if not otp:
        frappe.throw("OTP is required.")

    doc = frappe.get_doc("Bank Payment Request", payment_request)
    validate_payment_otp(doc, str(otp))
    doc.reload()
    return build_payment_response(doc)


@frappe.whitelist()
def submit_payment_details(payment_request, source_account, beneficiary_account, amount, currency, mode_of_payment):
    if not payment_request:
        frappe.throw("Payment request is required.")

    doc = frappe.get_doc("Bank Payment Request", payment_request)

    if doc.otp_status != "Verified":
        frappe.throw("OTP must be successfully verified before submitting payment details.")

    if doc.payment_status == "Completed":
        return build_payment_response(doc)

    if doc.payment_status == "Processing":
        frappe.throw("This payment request is already being processed.")

    if doc.payment_status in ("Pending", "Failed", "Rejected", "Error", "Expired"):
        frappe.throw(f"Payment request cannot be submitted because its current status is {doc.payment_status}.")

    if doc.payment_status != "Initiated":
        frappe.throw("Payment is not ready for processing.")

    try:
        amount = float(amount)
    except (TypeError, ValueError):
        frappe.throw("Payment amount must be a valid number.")

    if amount <= 0:
        frappe.throw("Payment amount must be greater than zero.")

    if amount != float(doc.amount):
        frappe.throw("Payment amount does not match the original payment request.")

    if currency != doc.currency:
        frappe.throw("Payment currency does not match the original payment request.")

    if mode_of_payment != doc.mode_of_payment:
        frappe.throw("Mode of payment does not match the original payment request.")

    if source_account != doc.source_account:
        frappe.throw("Source account does not match the original payment request.")

    if beneficiary_account != doc.beneficiary_account:
        frappe.throw("Beneficiary account does not match the original payment request.")

    return build_payment_response(doc)


@frappe.whitelist()
def get_payment_status(payment_request):
    if not payment_request:
        frappe.throw("Payment request is required.")

    payment_request_doc = frappe.get_doc("Bank Payment Request", payment_request)

    return build_payment_response(payment_request_doc)