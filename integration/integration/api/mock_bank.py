import requests
import frappe

def get_bank_configuration():
    configuration = frappe.db.get_value(
        "Bank Configuration",
        {"enabled": 1},
        [
            "name",
            "bank_name",
            "base_url",
            "api_key",
            "api_secret",
            "account_number",
            "currency",
            "enabled",
        ],
        as_dict=True,
    )

    if not configuration:
        frappe.throw("No enabled Bank Configuration is available.")

    if not configuration.base_url:
        frappe.throw("Mock Bank base URL is not configured.")

    if not configuration.api_key:
        frappe.throw("Mock Bank API key is not configured.")

    if not configuration.api_secret:
        frappe.throw("Mock Bank API secret is not configured.")

    if not configuration.account_number:
        frappe.throw("Mock Bank debit account number is not configured.")

    return configuration

def get_mock_bank_headers(configuration):
    return {
        "Authorization": f"token {configuration.api_key}:{configuration.api_secret}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

def initiate_payment(
    unique_id,
    beneficiary_account_number,
    amount,
    mode_of_payment,
    payment_status="INITIATED",
):
    if not unique_id:
        frappe.throw("Payment unique ID is required.")

    if not beneficiary_account_number:
        frappe.throw("Beneficiary account number is required.")

    if amount is None or amount == "":
        frappe.throw("Payment amount is required.")

    try:
        amount = float(amount)
    except (TypeError, ValueError):
        frappe.throw("Payment amount must be a valid number.")

    if amount <= 0:
        frappe.throw("Payment amount must be greater than zero.")

    if not mode_of_payment:
        frappe.throw("Mode of payment is required.")

    configuration = get_bank_configuration()
    headers = get_mock_bank_headers(configuration)

    url = (
        f"{configuration.base_url.rstrip('/')}"
        "/api/method/mock_bank.api.initiate_payment"
    )

    payload = {
        "unique_id": unique_id,
        "account_number": beneficiary_account_number,
        "payment_status": payment_status,
        "mode_of_payment": mode_of_payment,
        "amount": amount,
    }

    try:
        response = requests.post(
            url,
            json=payload,
            headers=headers,
            timeout=15,
        )
    except requests.RequestException:
        frappe.log_error(
            title="Mock Bank Connection Error",
            message=frappe.get_traceback(),
        )
        frappe.throw("Unable to connect to Mock Bank.")

    if not response.ok:
        frappe.log_error(
            title="Mock Bank Initiation Error",
            message=(
                f"HTTP Status: {response.status_code}\n"
                f"Response: {response.text}"
            ),
        )
        frappe.throw(
            f"Mock Bank returned HTTP {response.status_code}."
        )

    try:
        result = response.json()
    except ValueError:
        frappe.log_error(
            title="Invalid Mock Bank Initiation Response",
            message=response.text,
        )
        frappe.throw("Mock Bank returned an invalid initiation response.")

    data = result.get("message")
    if data is None:
        data = result

    if not isinstance(data, dict):
        frappe.log_error(
            title="Invalid Mock Bank Initiation Data",
            message=frappe.as_json(data),
        )
        frappe.throw("Mock Bank returned invalid initiation data.")

    return {
        "http_status": response.status_code,
        "data": data,
        "debit_account": configuration.account_number,
        "currency": configuration.currency,
        "beneficiary_account": beneficiary_account_number,
    }

def get_payment_status(unique_id):
    if not unique_id:
        frappe.throw("Payment unique ID is required.")

    configuration = get_bank_configuration()
    headers = get_mock_bank_headers(configuration)

    url = (
        f"{configuration.base_url.rstrip('/')}"
        "/api/method/mock_bank.api.get_payment_status"
    )

    payload = {
        "unique_id": unique_id,
    }

    try:
        response = requests.post(
            url,
            json=payload,
            headers=headers,
            timeout=15,
        )
    except requests.RequestException:
        frappe.log_error(
            title="Mock Bank Status Connection Error",
            message=frappe.get_traceback(),
        )
        frappe.throw("Unable to connect to Mock Bank.")

    try:
        result = response.json()
    except ValueError:
        frappe.log_error(
            title="Invalid Mock Bank Status Response",
            message=(
                f"HTTP Status: {response.status_code}\n"
                f"Response: {response.text}"
            ),
        )
        frappe.throw("Mock Bank returned an invalid status response.")

    data = result.get("message")
    if data is None:
        data = result

    if not isinstance(data, dict):
        frappe.log_error(
            title="Invalid Mock Bank Status Data",
            message=frappe.as_json(data),
        )
        frappe.throw("Mock Bank returned invalid payment status data.")

    return {
        "http_status": response.status_code,
        "data": data,
        "debit_account": configuration.account_number,
        "currency": configuration.currency,
    }