import frappe

from integration.integration.api.mock_bank import (
    get_payment_status,
    initiate_payment,
)

def expire_pending_otps():
    current_time = frappe.utils.now_datetime()

    expired_requests = frappe.get_all(
        "Bank Payment Request",
        filters={
            "otp_status": "Pending",
            "otp_expires_at": ["<=", current_time],
        },
        fields=["name", "request_id", "otp_expires_at"],
        order_by="otp_expires_at asc",
    )

    expired_count = 0

    for request_data in expired_requests:
        try:
            payment_request = frappe.get_doc(
                "Bank Payment Request",
                request_data.name,
            )

            if payment_request.otp_status != "Pending" or payment_request.otp_status == "Verified":
                continue

            if not payment_request.otp_expires_at:
                continue

            expiry_time = frappe.utils.get_datetime(
                payment_request.otp_expires_at
            )

            if current_time < expiry_time:
                continue

            payment_request.otp_status = "Expired"
            payment_request.payment_status = "Expired"
            payment_request.response_timestamp = current_time
            payment_request.save(ignore_permissions=True)

            expired_count += 1

            frappe.logger().info(
                "OTP expired: "
                f"Payment Request={payment_request.name}, "
                f"Request ID={payment_request.request_id}, "
                f"Expired At={payment_request.otp_expires_at}"
            )

        except Exception:
            frappe.db.rollback()
            frappe.log_error(
                title="Integration Payment Scheduler - OTP Expiry Error",
                message=(
                    f"Bank Payment Request: {request_data.name}\n\n"
                    f"{frappe.get_traceback()}"
                ),
            )

    return expired_count

def initiate_verified_payment(payment_request_name):
    payment_request = frappe.get_doc(
        "Bank Payment Request",
        payment_request_name,
    )

    if payment_request.otp_status != "Verified":
        return False

    if payment_request.payment_status != "Initiated":
        return False

    if payment_request.bank_request_id or payment_request.bank_transaction_id:
        return False

    if not payment_request.otp_expires_at:
        payment_request.otp_status = "Expired"
        payment_request.payment_status = "Expired"
        payment_request.response_timestamp = frappe.utils.now_datetime()
        payment_request.save(ignore_permissions=True)
        return False

    current_time = frappe.utils.now_datetime()
    expiry_time = frappe.utils.get_datetime(
        payment_request.otp_expires_at
    )

    if current_time >= expiry_time:
        payment_request.otp_status = "Expired"
        payment_request.payment_status = "Expired"
        payment_request.response_timestamp = current_time
        payment_request.save(ignore_permissions=True)
        return False

    try:
        bank_response = initiate_payment(
            unique_id=payment_request.request_id,
            beneficiary_account_number=payment_request.beneficiary_account,
            amount=payment_request.amount,
            mode_of_payment=payment_request.mode_of_payment,
            payment_status="INITIATED",
        )

        bank_http_status = bank_response.get("http_status")
        bank_data = bank_response.get("data") or {}

        if bank_http_status < 200 or bank_http_status >= 300:
            raise RuntimeError(
                f"Mock Bank returned HTTP {bank_http_status}."
            )

        payment_request.bank_response_code = str(
            bank_data.get(
                "response_code",
                bank_http_status,
            )
        )

        payment_request.bank_response_message = (
            bank_data.get(
                "message",
                bank_data.get(
                    "response_message",
                    "",
                ),
            )
        )

        payment_request.bank_request_id = (
            bank_data.get(
                "request_id",
                bank_data.get(
                    "bank_request_id",
                    "",
                ),
            )
        )

        payment_request.bank_transaction_id = (
            bank_data.get(
                "transaction_id",
                bank_data.get(
                    "bank_transaction_id",
                    "",
                ),
            )
        )

        payment_request.payment_status = "Initiated"
        payment_request.response_timestamp = frappe.utils.now_datetime()

        if not (
            payment_request.bank_request_id
            or payment_request.bank_transaction_id
        ):
            payment_request.payment_status = "Error"
            payment_request.bank_response_message = (
                payment_request.bank_response_message
                or "Mock Bank did not return a bank request or transaction ID."
            )

        payment_request.save(ignore_permissions=True)

        frappe.logger().info(
            "Integration Payment Initiated: "
            f"Request={payment_request.request_id}, "
            f"Bank Request={payment_request.bank_request_id}, "
            f"Bank Transaction={payment_request.bank_transaction_id}, "
            f"Status={payment_request.payment_status}"
        )

        return True

    except Exception:
        payment_request.payment_status = "Error"
        payment_request.bank_response_message = frappe.get_traceback()
        payment_request.response_timestamp = frappe.utils.now_datetime()

        payment_request.save(ignore_permissions=True)

        frappe.log_error(
            title="Integration Payment Scheduler - Mock Bank Initiation Error",
            message=(
                f"Bank Payment Request: {payment_request.name}\n"
                f"Request ID: {payment_request.request_id}\n\n"
                f"{frappe.get_traceback()}"
            ),
        )

        return False

def map_bank_payment_status(bank_http_status, bank_data):
    if bank_http_status < 200 or bank_http_status >= 300:
        return "Failed"

    bank_status = str(
        bank_data.get(
            "payment_status",
            bank_data.get(
                "status",
                "",
            ),
        )
    ).strip().upper()

    if bank_status in ("INITIATED", "PENDING"):
        return "Pending"

    if bank_status == "PROCESSING":
        return "Processing"

    if bank_status in ("COMPLETED", "SUCCESS", "SUCCESSFUL"):
        return "Completed"

    if bank_status in ("FAILED", "FAILURE"):
        return "Failed"

    if bank_status == "REJECTED":
        return "Rejected"

    if bank_status == "NOT_FOUND":
        return "Error"

    if bank_status == "ERROR":
        return "Error"

    return "Error"

def poll_payment_status(payment_request_name):
    payment_request = frappe.get_doc(
        "Bank Payment Request",
        payment_request_name,
    )

    if payment_request.payment_status in (
        "Completed",
        "Failed",
        "Rejected",
        "Error",
        "Expired",
    ):
        return False

    if not (
        payment_request.bank_request_id
        or payment_request.bank_transaction_id
    ):
        return False

    try:
        bank_response = get_payment_status(
            unique_id=payment_request.request_id
        )

        bank_http_status = bank_response.get("http_status")
        bank_data = bank_response.get("data") or {}

        payment_status = map_bank_payment_status(
            bank_http_status,
            bank_data,
        )

        payment_request.bank_response_code = str(
            bank_data.get(
                "response_code",
                bank_http_status,
            )
        )

        payment_request.bank_response_message = (
            bank_data.get(
                "response_message",
                bank_data.get(
                    "message",
                    "",
                ),
            )
        )

        bank_request_id = bank_data.get(
            "request_id",
            bank_data.get(
                "bank_request_id",
            ),
        )

        bank_transaction_id = bank_data.get(
            "transaction_id",
            bank_data.get(
                "bank_transaction_id",
            ),
        )

        if bank_request_id:
            payment_request.bank_request_id = bank_request_id

        if bank_transaction_id:
            payment_request.bank_transaction_id = bank_transaction_id

        payment_request.payment_status = payment_status
        payment_request.response_timestamp = (
            bank_data.get("response_timestamp")
            or frappe.utils.now_datetime()
        )

        if payment_status == "Completed":
            payment_request.processed_at = (
                bank_data.get("processed_at")
                or frappe.utils.now_datetime()
            )

        payment_request.save(ignore_permissions=True)

        frappe.logger().info(
            "Integration Payment Status Updated: "
            f"Request={payment_request.request_id}, "
            f"Bank Status={bank_data.get('payment_status')}, "
            f"Final Status={payment_status}"
        )

        return True

    except Exception:
        payment_request.payment_status = "Error"
        payment_request.bank_response_message = frappe.get_traceback()
        payment_request.response_timestamp = frappe.utils.now_datetime()
        payment_request.save(ignore_permissions=True)

        frappe.log_error(
            title="Integration Payment Scheduler - Payment Status Error",
            message=(
                f"Bank Payment Request: {payment_request.name}\n"
                f"Request ID: {payment_request.request_id}\n\n"
                f"{frappe.get_traceback()}"
            ),
        )

        return False

def process_otp_verified_payments():
    expired_count = expire_pending_otps()

    if expired_count:
        frappe.logger().info(
            "Integration Payment Scheduler: "
            f"Expired {expired_count} OTP request(s)."
        )

    initiation_requests = frappe.get_all(
        "Bank Payment Request",
        filters={
            "otp_status": "Verified",
            "payment_status": "Initiated",
            "bank_request_id": ["in", ["", None]],
            "bank_transaction_id": ["in", ["", None]],
        },
        fields=["name"],
        order_by="creation asc",
    )

    initiated = 0
    initiation_failed = 0

    for request_data in initiation_requests:
        try:
            if initiate_verified_payment(request_data.name):
                initiated += 1
            else:
                initiation_failed += 1
        except Exception:
            initiation_failed += 1
            frappe.db.rollback()
            frappe.log_error(
                title="Integration Payment Scheduler - Initiation Error",
                message=(
                    f"Bank Payment Request: {request_data.name}\n\n"
                    f"{frappe.get_traceback()}"
                ),
            )

    status_requests = frappe.get_all(
        "Bank Payment Request",
        filters={
            "otp_status": "Verified",
            "payment_status": [
                "in",
                [
                    "Initiated",
                    "Pending",
                    "Processing",
                ],
            ],
        },
        or_filters=[
            ["Bank Payment Request", "bank_request_id", "!=", ""],
            ["Bank Payment Request", "bank_transaction_id", "!=", ""],
        ],
        fields=["name"],
        order_by="creation asc",
    )

    status_updated = 0
    status_failed = 0

    for request_data in status_requests:
        try:
            if poll_payment_status(request_data.name):
                status_updated += 1
            else:
                status_failed += 1
        except Exception:
            status_failed += 1
            frappe.db.rollback()
            frappe.log_error(
                title="Integration Payment Scheduler - Status Poll Error",
                message=(
                    f"Bank Payment Request: {request_data.name}\n\n"
                    f"{frappe.get_traceback()}"
                ),
            )

    frappe.logger().info(
        "Integration Payment Scheduler finished: "
        f"Initiated={initiated}, "
        f"Initiation Errors={initiation_failed}, "
        f"Status Updated={status_updated}, "
        f"Status Errors={status_failed}"
    )