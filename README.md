# Bank Payment Integration Service (Frappe)

`integration` is a Frappe application that exposes payment-request methods for a separate ERPNext customization app. It stores bank configuration and payment request records, provides OTP generation and validation, and includes a mock-bank API implementation for development/testing.

## Main components

- **Bank Configuration** — stores bank name, base URL, API key/secret, debit account number, currency, and enabled status.
- **Bank Payment Request** — records the originating ERP site/document, amount, beneficiary and source accounts, payment mode, OTP state, payment state, bank response fields, and timestamps.
- **Payment API** — methods to create a payment request, generate and validate an OTP, submit payment details, and retrieve payment status.
- **OTP utilities** — generate OTP values, hash them, store OTP-related state, and validate entered OTPs.
- **Mock Bank API** — provides mock payment initiation and status operations using the configured bank settings.
- **Scheduler utilities** — expire pending OTPs, process verified payment requests, poll payment status, and map bank responses to internal statuses.

## Payment modes and statuses

The Bank Payment Request DocType defines payment modes `NEFT`, `RTGS`, `IMPS`, and `UPI`. It also records OTP states such as Pending, Verified, Failed, and Expired, and payment states including Initiated, Pending, Processing, Completed, Failed, Rejected, Error, and Expired.

## Technology

- Frappe Framework v16
- Python
- Frappe DocTypes and whitelisted methods
- HTTP requests
- Python standard-library hashing and secure random utilities
- Frappe scheduler

## Prerequisites

- A working Frappe v16 bench and site
- Network access from the ERPNext customization site to this integration site
- Bank configuration values for the intended integration
- The companion `frappe_PAYMENT_project_ERPNext_Customization` app for the complete cross-site workflow

## Install

```bash
cd /path/to/frappe-bench
bench get-app https://github.com/KARTHIKEYAN-GHOST/frappe_PAYMENT_project_Integration.git --branch version-16
bench --site your-site-name install-app integration
bench --site your-site-name migrate
```

Use a branch compatible with the Frappe version installed in the bench.

## Configuration and flow

1. Create a Bank Configuration record.
2. Set the bank name, base URL, API credentials, debit account, currency, and enabled flag.
3. Configure the ERPNext-side Integration Site API credentials so the two sites can authenticate requests.
4. Create a payment request through the whitelisted API.
5. Generate and validate the OTP.
6. Submit payment details after verification.
7. Retrieve or poll the payment status.

The repository includes a mock-bank module for development. Configure and test the mock flow before connecting any external banking endpoint.

## Development

```bash
cd /path/to/frappe-bench
bench start
```

The app includes pre-commit configuration and CI workflows. Enable local hooks from the app directory with:

```bash
pre-commit install
```

## Security notes

Bank credentials, API secrets, OTP data, and payment records are sensitive. Restrict DocType permissions, avoid logging secrets or OTP values, use HTTPS between sites, rotate credentials, and validate request signatures and idempotency. The mock-bank implementation is not a substitute for a bank-certified integration or security review.
