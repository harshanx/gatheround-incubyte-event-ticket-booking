# Test report

Run date: 2026-12-13 (Asia/Kolkata)

## Backend acceptance suite

Command: `py -m unittest discover -s tests -v`

Result: **15 tests passed**.

```text
Ran 15 tests
OK
```

The suite covers authentication and registration, admin authorization, event creation and validation, event search, inventory reservation, booking price snapshots, ownership, cancellation, event-time rules, Razorpay order holds, captured-payment verification, and invalid webhook signatures.

The test run emitted a Starlette deprecation warning about the installed `httpx` test transport. It did not affect the results.

## Frontend production build

Command: `cd frontend; npm run build`

Result: **passed with Vite 6.4.6**.

## Notes

These checks use local test data and mocked Razorpay calls; they do not charge a real payment account or prove that hosted Razorpay credentials/webhook settings are configured. End-to-end payment validation requires Razorpay Test Mode credentials on the deployed API and a successful test checkout/webhook cycle.
