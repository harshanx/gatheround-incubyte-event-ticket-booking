# Test report

Run date: 2026-12-13 (Asia/Kolkata)

Command: `py -m unittest discover -s tests -v`

Initial test-first run: red because `app.main` did not exist.

Final result: **12 tests passed**.

```text
Ran 12 tests in 4.732s
OK
```

Frontend build: `cd frontend; npm run build` — passed with Vite 6.4.6.

Compose validation: `docker compose config -q` — passed.

The environment emitted a Starlette deprecation warning about the installed `httpx` test transport; it did not affect the test results.

| Area | Cases |
| --- | --- |
| Authentication | Registration and login issue a bearer token |
| Event administration | Admin-only create and duplicate event-code rejection |
| Booking | Inventory reservation and total-price snapshot |
| Validation | Invalid and over-capacity requests preserve available seats |
| Cancellation | Ownership, seat restoration, and duplicate-cancel rejection |
| Date rules | Past events cannot be booked |
| Search | Name, category, and price filters |
