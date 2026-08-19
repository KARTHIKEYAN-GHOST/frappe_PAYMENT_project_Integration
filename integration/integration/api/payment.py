import frappe

from integration.integration.api.mock_bank import (
    get_payment_status as get_mock_bank_payment_status,
    initiate_payment,
)

from integration.integration.api.otp import (
    generate_payment_otp,
    validate_payment_otp,
)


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
        "success": True,
        "request_id": payment_request.request_id,
        "otp": otp,
        "otp_expires_at": payment_request.otp_expires_at,
        "payment_status": payment_request.payment_status,
        "source_account": payment_request.source_account,
        "beneficiary_account": payment_request.beneficiary_account,
    }


@frappe.whitelist()
def generate_otp(payment_request):
    if not payment_request:
        frappe.throw("Payment request is required.")

    doc = frappe.get_doc("Bank Payment Request", payment_request)
    otp = generate_payment_otp(doc)

    return {
        "success": True,
        "request_id": doc.request_id,
        "otp": otp,
        "otp_expires_at": doc.otp_expires_at,
        "payment_status": doc.payment_status,
        "source_account": doc.source_account,
        "beneficiary_account": doc.beneficiary_account,
    }


@frappe.whitelist()
def validate_otp(payment_request, otp):
    if not payment_request:
        frappe.throw("Payment request is required.")

    if not otp:
        frappe.throw("OTP is required.")

    doc = frappe.get_doc("Bank Payment Request", payment_request)
    validate_payment_otp(doc, str(otp))

    return {
        "success": True,
        "request_id": doc.request_id,
        "otp_status": doc.otp_status,
        "otp_verified_at": doc.otp_verified_at,
        "payment_status": doc.payment_status,
        "source_account": doc.source_account,
        "beneficiary_account": doc.beneficiary_account,
    }


@frappe.whitelist()
def submit_payment_details(payment_request, source_account, beneficiary_account, amount, currency, mode_of_payment):
    if not payment_request:
        frappe.throw("Payment request is required.")

    if not source_account:
        frappe.throw("Source account is required.")

    if not beneficiary_account:
        frappe.throw("Beneficiary account is required.")

    if not amount and amount != 0:
        frappe.throw("Payment amount is required.")

    if not currency:
        frappe.throw("Payment currency is required.")

    if not mode_of_payment:
        frappe.throw("Mode of payment is required.")

    payment_request_doc = frappe.get_doc("Bank Payment Request", payment_request)

    if payment_request_doc.otp_status != "Verified":
        frappe.throw("OTP must be successfully verified before submitting payment details.")

    if payment_request_doc.payment_status == "Completed":
        return {
            "success": True,
            "request_id": payment_request_doc.request_id,
            "payment_status": "Completed",
            "source_account": payment_request_doc.source_account,
            "beneficiary_account": payment_request_doc.beneficiary_account,
            "amount": payment_request_doc.amount,
            "currency": payment_request_doc.currency,
            "mode_of_payment": payment_request_doc.mode_of_payment,
            "bank_request_id": payment_request_doc.bank_request_id,
            "bank_transaction_id": payment_request_doc.bank_transaction_id,
            "bank_response_code": payment_request_doc.bank_response_code,
            "bank_response_message": payment_request_doc.bank_response_message,
            "processed_at": payment_request_doc.processed_at,
        }

    if payment_request_doc.payment_status == "Processing":
        frappe.throw("This payment request is already being processed.")

    if payment_request_doc.payment_status == "Pending":
        frappe.throw("This payment request is already pending. Do not submit it again.")

    if payment_request_doc.payment_status != "OTP Verified":
        frappe.throw("Payment is not ready for processing.")

    try:
        amount = float(amount)
    except (TypeError, ValueError):
        frappe.throw("Payment amount must be a valid number.")

    if amount <= 0:
        frappe.throw("Payment amount must be greater than zero.")

    if amount != float(payment_request_doc.amount):
        frappe.throw("Payment amount does not match the original payment request.")

    if currency != payment_request_doc.currency:
        frappe.throw("Payment currency does not match the original payment request.")

    if mode_of_payment != payment_request_doc.mode_of_payment:
        frappe.throw("Mode of payment does not match the original payment request.")

    if source_account != payment_request_doc.source_account:
        frappe.throw("Source account does not match the original payment request.")

    if beneficiary_account != payment_request_doc.beneficiary_account:
        frappe.throw("Beneficiary account does not match the original payment request.")

    payment_request_doc.payment_status = "Processing"
    payment_request_doc.save(ignore_permissions=True)

    try:
        bank_response = initiate_payment(
            unique_id=payment_request_doc.request_id,
            beneficiary_account_number=payment_request_doc.beneficiary_account,
            amount=payment_request_doc.amount,
            mode_of_payment=payment_request_doc.mode_of_payment,
            payment_status="COMPLETED",
        )
    except Exception:
        payment_request_doc.payment_status = "Error"
        payment_request_doc.bank_response_message = frappe.get_traceback()
        payment_request_doc.response_timestamp = frappe.utils.now_datetime()
        payment_request_doc.save(ignore_permissions=True)
        raise

    bank_http_status = bank_response.get("http_status")
    bank_data = bank_response.get("data") or {}

    payment_request_doc.bank_response_code = str(
        bank_data.get("response_code", bank_http_status)
    )
    payment_request_doc.bank_response_message = bank_data.get(
        "message", bank_data.get("response_message", "")
    )
    payment_request_doc.bank_request_id = bank_data.get(
        "request_id", bank_data.get("bank_request_id", "")
    )
    payment_request_doc.bank_transaction_id = bank_data.get(
        "transaction_id", bank_data.get("bank_transaction_id", "")
    )
    payment_request_doc.response_timestamp = frappe.utils.now_datetime()

    bank_status = str(
        bank_data.get("payment_status", bank_data.get("status", ""))
    ).upper()

    if bank_http_status != 200:
        payment_request_doc.payment_status = "Failed"
    elif bank_status in ("COMPLETED", "SUCCESS", "SUCCESSFUL"):
        payment_request_doc.payment_status = "Completed"
    elif bank_status in ("PENDING", "PROCESSING"):
        payment_request_doc.payment_status = "Pending"
    elif bank_status == "REJECTED":
        payment_request_doc.payment_status = "Rejected"
    elif bank_status in ("FAILED", "FAILURE"):
        payment_request_doc.payment_status = "Failed"
    else:
        payment_request_doc.payment_status = "Processing"

    if payment_request_doc.payment_status == "Completed":
        payment_request_doc.processed_at = frappe.utils.now_datetime()

    payment_request_doc.save(ignore_permissions=True)

    return {
        "success": True,
        "request_id": payment_request_doc.request_id,
        "payment_status": payment_request_doc.payment_status,
        "source_account": payment_request_doc.source_account,
        "beneficiary_account": payment_request_doc.beneficiary_account,
        "amount": payment_request_doc.amount,
        "currency": payment_request_doc.currency,
        "mode_of_payment": payment_request_doc.mode_of_payment,
        "bank_request_id": payment_request_doc.bank_request_id,
        "bank_transaction_id": payment_request_doc.bank_transaction_id,
        "bank_response_code": payment_request_doc.bank_response_code,
        "bank_response_message": payment_request_doc.bank_response_message,
        "processed_at": payment_request_doc.processed_at,
    }


@frappe.whitelist()
def get_payment_status(payment_request):
    if not payment_request:
        frappe.throw("Payment request is required.")

    payment_request_doc = frappe.get_doc("Bank Payment Request", payment_request)
    unique_id = payment_request_doc.request_id

    if not unique_id:
        frappe.throw("Payment request does not have a request ID.")

    try:
        bank_response = get_mock_bank_payment_status(unique_id=unique_id)
    except Exception:
        frappe.log_error(
            title="Payment Status - Mock Bank Error",
            message=frappe.get_traceback(),
        )
        raise

    bank_http_status = bank_response.get("http_status")
    bank_data = bank_response.get("data") or {}

    payment_status = str(bank_data.get("payment_status", "")).strip().upper()
    response_code = bank_data.get("response_code")
    response_message = bank_data.get(
        "response_message", bank_data.get("message", "")
    )
    request_id = bank_data.get("request_id", unique_id)
    transaction_id = bank_data.get("transaction_id")
    processed_at = bank_data.get("processed_at")
    response_timestamp = bank_data.get("response_timestamp")

    if payment_status == "COMPLETED":
        normalized_status = "Completed"
    elif payment_status == "PENDING":
        normalized_status = "Pending"
    elif payment_status == "PROCESSING":
        normalized_status = "Processing"
    elif payment_status == "FAILED":
        normalized_status = "Failed"
    elif payment_status == "REJECTED":
        normalized_status = "Rejected"
    elif payment_status == "NOT_FOUND":
        normalized_status = "NOT_FOUND"
    elif payment_status == "ERROR":
        normalized_status = "Error"
    else:
        normalized_status = payment_status or "UNKNOWN"

    if transaction_id:
        payment_request_doc.bank_transaction_id = transaction_id

    if response_code:
        payment_request_doc.bank_response_code = response_code

    if response_message:
        payment_request_doc.bank_response_message = response_message

    if processed_at:
        payment_request_doc.processed_at = processed_at

    payment_request_doc.response_timestamp = (response_timestamp or frappe.utils.now_datetime())

    if normalized_status == "Completed":
        payment_request_doc.payment_status = "Completed"
    elif normalized_status == "Pending":
        payment_request_doc.payment_status = "Pending"
    elif normalized_status == "Processing":
        payment_request_doc.payment_status = "Processing"
    elif normalized_status == "Failed":
        payment_request_doc.payment_status = "Failed"
    elif normalized_status == "Rejected":
        payment_request_doc.payment_status = "Rejected"
    elif normalized_status == "Error":
        payment_request_doc.payment_status = "Error"

    payment_request_doc.save(ignore_permissions=True)

    return {
        "success": True,
        "request_id": request_id,
        "payment_status": normalized_status,
        "bank_request_id": payment_request_doc.bank_request_id,
        "bank_transaction_id": transaction_id,
        "bank_response_code": response_code,
        "bank_response_message": response_message,
        "processed_at": processed_at,
        "response_timestamp": response_timestamp,
        "http_status": bank_http_status,
    }