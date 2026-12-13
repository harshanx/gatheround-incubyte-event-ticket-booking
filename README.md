# Gatheround — Event Ticket Booking

Gatheround is an event discovery and ticket booking application built for the Incubyte Event Ticket Booking assessment. It pairs a responsive React client with a FastAPI REST API, SQLAlchemy persistence, and Razorpay Checkout.

> **Project status:** The application and Razorpay payment flow are implemented and deployed. Checkout requires Razorpay credentials and a webhook secret configured on the API service. Until those values are present, order creation returns `503` and no payment can be taken.

## Live project

- **Web app:** [gatheround-web-6k2n.onrender.com](https://gatheround-web-6k2n.onrender.com)
- **API:** [gatheround-api-6k2n.onrender.com](https://gatheround-api-6k2n.onrender.com)
- **Interactive API docs:** [gatheround-api-6k2n.onrender.com/docs](https://gatheround-api-6k2n.onrender.com/docs)
- **Source repository:** [harshanx/gatheround-incubyte-event-ticket-booking](https://github.com/harshanx/gatheround-incubyte-event-ticket-booking)

The demo uses Render free plans. Free web services can sleep while idle; the free PostgreSQL instance used by this assessment stack expires after 30 days. Check current Render plan terms before relying on the demo for ongoing use.

## Product capabilities

- Discover upcoming events across music, arts and culture, food and drink, community, and sports.
- Search and filter by text, event name, event code, venue, category, time window, and price range.
- Register and sign in with email and password; authenticated requests use short-lived JWT bearer tokens.
- Reserve tickets through Razorpay Checkout, with server-created orders and a 15-minute inventory hold.
- View booking status and cancel a paid booking before the event starts; the API requests a full Razorpay refund.
- Give event management permissions only to addresses configured in the API's `ADMIN_EMAILS` setting.
- Let admins create, update, and remove events without booking history, and add inventory to existing events.
- Preserve event and booking history; an event with any booking cannot be deleted.
- Browse and book from desktop and mobile layouts, with keyboard focus states and touch-sized controls.

## System architecture

```mermaid
flowchart LR
    Browser[Browser]
    Web[React and Vite client]
    API[FastAPI REST API]
    ORM[SQLAlchemy]
    DB[(SQLite locally or PostgreSQL)]
    RP[Razorpay Orders and Payments API]

    Browser --> Web
    Web -->|JSON and bearer token| API
    API --> ORM
    ORM --> DB
    API -->|Create order, fetch payment, refund| RP
    RP -->|Signed payment.captured webhook| API
```

### Main responsibilities

| Area | Responsibility | Entry points |
| --- | --- | --- |
| Web client | Event discovery, authentication, booking UI, admin UI, Razorpay Checkout | `frontend/src/App.jsx`, `frontend/src/api.js` |
| Visual system | Responsive layouts, typography, controls, modal and event-card styling | `frontend/src/styles.css` |
| API | Authentication, event rules, inventory, booking lifecycle, payment callbacks | `app/main.py` |
| Persistence | User, event, booking, and webhook-event models | `app/models.py`, `app/database.py` |
| Validation | Request and response contracts | `app/schemas.py` |
| Payment provider | Razorpay API requests, checkout signature checks, webhook signature checks, refunds | `app/razorpay.py` |
| Acceptance tests | API behavior for authentication, event rules, bookings, and payment flow | `tests/test_api.py` |
| Hosting | Render Blueprint for API, static client, and PostgreSQL | `render.yaml` |

## Booking and payment lifecycle

The browser never decides whether a payment succeeded. The API creates the order and only confirms a booking after validating the checkout signature and retrieving a captured payment from Razorpay.

```mermaid
sequenceDiagram
    actor Guest
    participant Web as React client
    participant API as FastAPI
    participant DB as Database
    participant RP as Razorpay

    Guest->>Web: Choose event and ticket count
    Web->>API: POST /api/events/{id}/orders
    API->>DB: Atomically reserve seats; create pending booking
    API->>RP: Create INR order
    RP-->>API: order_id and amount
    API-->>Web: Checkout key, order, amount
    Web->>RP: Open Razorpay Checkout
    RP-->>Web: payment_id, order_id, signature
    Web->>API: POST /api/payments/verify
    API->>API: Validate HMAC checkout signature
    API->>RP: Fetch payment status
    RP-->>API: Captured payment details
    API->>DB: Confirm booking and save payment ID
    RP-->>API: Signed payment.captured webhook (also supported)
```

### Payment and inventory rules

1. The API checks event availability and atomically decrements inventory before requesting a Razorpay order. This prevents concurrent requests from overselling seats.
2. The booking is stored as `pending`; its price is snapshotted, and the seat hold lasts 15 minutes.
3. The Razorpay order amount is calculated in paise from the server-side event price. Orders must be INR and at least ₹1.00.
4. Checkout completion is not trusted by itself. The API verifies Razorpay's HMAC signature using the order ID stored on the booking, fetches the payment from Razorpay, and checks order ID, amount, currency, and `captured` status.
5. A valid captured payment changes the booking to `confirmed`. The signed `payment.captured` webhook can also confirm it; webhook event IDs are stored to deduplicate retries.
6. An expired pending hold changes to `cancelled` and returns its seats when a later event, search, booking-list, or order request runs. There is no background expiry worker.
7. If payment arrives after the hold expires or the event starts, the API requests a full refund. Cancelling a confirmed paid booking before the event also requests a full refund and returns its seats.

## Technology

- **Frontend:** React 18, Vite 6, Tailwind CSS 3, Lucide icons, Razorpay Checkout.js.
- **Backend:** Python 3.11+, FastAPI, Pydantic, SQLAlchemy 2, Uvicorn.
- **Authentication:** PBKDF2 password hashing and HS256 JWT bearer tokens.
- **Database:** SQLite for zero-setup local development; PostgreSQL for Compose and hosted deployment.
- **Payments:** Razorpay Orders API, Checkout signature verification, Payments API status checks, signed webhooks, and refunds.
- **Deployment:** Docker, Docker Compose, and a Render Blueprint.

## Run locally

### Requirements

- Python 3.11 or newer
- Node.js 20 or newer
- Docker Desktop, only if using the Compose setup

### Start the API

From the repository root in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
$env:ADMIN_EMAILS = "admin@example.com"
$env:JWT_SECRET = "local-development-secret-change-this-before-deploying"
py -m uvicorn app.main:app --reload --port 8000
```

The local API uses `sqlite:///./data/ticketing.db` by default. The database directory is created automatically. Health check: [http://localhost:8000/api/health](http://localhost:8000/api/health). Interactive docs: [http://localhost:8000/docs](http://localhost:8000/docs).

### Start the web client

In a second PowerShell terminal:

```powershell
cd frontend
npm ci
$env:VITE_API_URL = "http://localhost:8000"
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). To populate a local demo database, run `py -m app.seed_demo` from the repository root. It inserts future events and is safe to rerun.

To use the online checkout locally, configure the three Razorpay server variables described below in the API terminal before starting Uvicorn. Never set `RAZORPAY_KEY_SECRET` or `RAZORPAY_WEBHOOK_SECRET` as `VITE_*` variables.

## Razorpay integration

Razorpay is integrated as a server-verified payment gateway. The frontend receives only the publishable `RAZORPAY_KEY_ID` and the server-created order details; the key secret and webhook secret remain on the API.

### Configure credentials

Use **Razorpay Test Mode** first. Set these variables on the API service (or in the local API environment):

| Variable | Purpose | Secret? |
| --- | --- | --- |
| `RAZORPAY_KEY_ID` | Public Checkout key ID; returned to the authenticated client when creating an order | No, but keep it server-configured |
| `RAZORPAY_KEY_SECRET` | Authenticates API requests and verifies Checkout signatures | **Yes** |
| `RAZORPAY_WEBHOOK_SECRET` | Verifies the raw body signature on Razorpay webhooks | **Yes** |

Never commit real credentials, send them in client code, or paste them into issue text. The `.env.example` contains empty placeholders only.

### Configure the hosted webhook

In the Razorpay Dashboard, create a webhook with:

- **Endpoint:** `https://gatheround-api-6k2n.onrender.com/api/payments/webhook`
- **Event:** `payment.captured`
- **Secret:** use the same value as `RAZORPAY_WEBHOOK_SECRET` on the API service

Add the key ID, key secret, and webhook secret to the **`gatheround-api-6k2n` service's Environment settings** in Render, then redeploy the API. Adding values to an environment group that is not linked to that API service does not configure the service. Once configured, run a Test Mode checkout and confirm the payment, booking status, webhook delivery, and refund flow before switching to live keys.

### Payment endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/events/{event_id}/orders` | Authenticated request; reserves seats and creates a Razorpay order |
| `POST` | `/api/payments/verify` | Authenticated checkout callback; verifies signature and captured payment |
| `POST` | `/api/payments/webhook` | Verifies the raw-body webhook signature and deduplicates the event ID |
| `POST` | `/api/bookings/{booking_id}/cancel` | Owner cancellation before event start; requests a full refund for paid bookings |

When payment keys are missing, the order endpoint returns `503 Online payments are not configured yet`. This is intentional fail-closed behavior; it does not create a free confirmed booking in production.

## REST API overview

All API paths are prefixed with `/api`. Public routes are marked **Public**; **Signed in** routes require `Authorization: Bearer <token>`; admin routes require an account whose email appears in `ADMIN_EMAILS`.

| Method | Path | Access | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | API and database health check |
| `POST` | `/api/auth/register` | Public | Create an account and return a token |
| `POST` | `/api/auth/login` | Public | Authenticate and return a token |
| `GET` | `/api/auth/me` | Signed in | Read the current account |
| `GET` | `/api/events` | Public | List upcoming events; supports bounded `limit` and `offset` |
| `GET` | `/api/events/search` | Public | Search by `q`, `name`, `venue`, `category`, `starts_after`, `starts_before`, `min_price`, and `max_price` |
| `POST` | `/api/events` | Admin | Create an event |
| `PUT` | `/api/events/{event_id}` | Admin | Update an event |
| `DELETE` | `/api/events/{event_id}` | Admin | Delete an event only if it has no booking history |
| `POST` | `/api/events/{event_id}/add-seats` | Admin | Increase event inventory |
| `POST` | `/api/events/{event_id}/orders` | Signed in | Hold tickets and create a Razorpay order (`{"tickets": 2}`) |
| `GET` | `/api/bookings/me` | Signed in | List the current user's bookings |
| `POST` | `/api/bookings/{booking_id}/cancel` | Booking owner | Cancel a confirmed booking before its event starts |
| `POST` | `/api/payments/verify` | Signed in | Verify Checkout result and confirm payment |
| `POST` | `/api/payments/webhook` | Razorpay signature | Handle captured payment notifications |
| `POST` | `/api/events/{event_id}/book` | Development only | Legacy direct-booking route; returns `410` in production |

Event creation requires an ISO-8601 `starts_at` value with a timezone. Booking requests accept `1–10,000` tickets; event inventory and atomic reservation checks determine whether the requested quantity can be fulfilled. Event listings are capped at 250 records per request.

## Data model and business invariants

- **User:** name, unique email, PBKDF2 password hash, admin flag, creation time.
- **Event:** case-insensitively unique code, name, venue, category, timezone-aware start time, fixed-precision price, seats available, description.
- **Booking:** user, event, ticket count, price snapshot, status (`pending`, `confirmed`, or `cancelled`), Razorpay order/payment IDs, optional payment-hold expiry.
- **PaymentWebhookEvent:** unique Razorpay webhook event ID for duplicate-delivery detection.

Key invariants enforced by validation and database operations:

- Seat reservation is a conditional SQL update, so competing requests cannot reserve the same remaining seats.
- Cancelling a booking returns seats once; ownership and event-time rules are checked before cancellation.
- Event codes are unique without regard to case.
- Prices use decimal values in storage; Razorpay amounts are sent as integer paise.
- Event start times must include a timezone, and past events cannot be booked.
- Registration cannot grant admin privileges from client input; roles come from server configuration.

## Tests and build

Backend acceptance tests use Python's `unittest` runner and FastAPI's `TestClient`:

```powershell
py -m unittest discover -s tests -v
```

The suite covers authentication, admin authorization, event validation, search, inventory, ownership, cancellation, Razorpay order holds, captured-payment verification, and invalid webhook signatures. The most recent test and build notes are in [`TEST_REPORT.md`](TEST_REPORT.md).

Build the production frontend bundle:

```powershell
cd frontend
npm ci
npm run build
```

## Docker Compose

For a local PostgreSQL-backed stack, copy `.env.example` to `.env`, replace the placeholder `JWT_SECRET` and `POSTGRES_PASSWORD` with unique secrets, set `ADMIN_EMAILS`, and run:

```powershell
docker compose up --build -d
```

The client is served at [http://localhost:8080](http://localhost:8080); Nginx serves the SPA and proxies `/api` to FastAPI. PostgreSQL data persists in the `postgres_data` volume. Optional Razorpay variables in `.env` enable local Test Mode checkout.

This Compose file is a reproducible assessment/demo deployment, not a complete commercial production platform. A production rollout should use durable managed database backups, monitored migrations, payment reconciliation/alerting, secret rotation, and an appropriate availability plan.

## Render deployment

The root [`render.yaml`](render.yaml) defines a static frontend, a Docker-based FastAPI service, and PostgreSQL in Singapore. Connect the GitHub repository to Render as a Blueprint to provision the demo. Set `ADMIN_EMAILS` and Razorpay variables in the API service's environment settings. Do not put backend secrets in frontend build variables.

The selected free demo plan sleeps after inactivity, and its free PostgreSQL database is temporary. Use paid, durable infrastructure and verify the current platform limits before serving real users or payments.

## Repository guide

```text
app/
  main.py          FastAPI routes, authorization, booking rules, payment lifecycle
  models.py        SQLAlchemy entities and constraints
  schemas.py       Pydantic API contracts
  database.py      SQLite/PostgreSQL engine setup
  razorpay.py      Razorpay API client and signature helpers
  seed_demo.py     Idempotent local demo-event seed
frontend/
  src/App.jsx      React application and product flows
  src/api.js       API client and display helpers
  src/styles.css   Responsive visual system
tests/
  test_api.py      Backend acceptance tests
screenshots/       UI screenshot used in the project overview
prompts/           Assessment conversation and AI-use context
render.yaml        Render Blueprint
docker-compose.yml Local PostgreSQL-backed stack
```

## Engineering approach and AI disclosure

The API is organized around explicit request schemas, small service helpers, conditional database updates, and acceptance tests for observable business behavior. The assessment was developed iteratively using an XP-style test-first workflow: define an expected behavior, implement the smallest change, run the acceptance suite, and refactor while preserving the behavior.

OpenAI Codex assisted with assessment review, test drafting, implementation, UI work, and documentation. The project includes the visible prompt/context record in [`prompts/codex-chat.md`](prompts/codex-chat.md). Generated code and explanations still require human review; the repository does not claim that AI output is automatically correct. Commits authored with Codex include the standard `Co-authored-by` trailer.

## Known limitations and production follow-up

- Hosted Razorpay checkout remains unavailable until valid credentials and the webhook secret are configured on the API service.
- The demo seed data is illustrative; it is not synchronized to a live event inventory provider.
- There is no background job for hold expiry, email delivery, or payment reconciliation. Expired holds are released on subsequent API reads/orders.
- `create_all` bootstraps an empty database, and startup applies additive payment-column changes for the existing assessment database. A long-lived production service should move schema evolution to Alembic migrations.
- The free Render deployment is a temporary demo environment with sleep and database-retention limits.

## Assessment artifacts

- [`TEST_REPORT.md`](TEST_REPORT.md) — recorded test/build results.
- [`screenshots/homepage.png`](screenshots/homepage.png) — event discovery UI screenshot.
- [`prompts/codex-chat.md`](prompts/codex-chat.md) — AI-use and assessment conversation context.
