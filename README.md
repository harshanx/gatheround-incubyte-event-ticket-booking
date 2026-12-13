# Gatheround — Event Ticket Booking

Gatheround is an event discovery and ticket booking SPA built for the Incubyte Event Ticket Booking TDD kata. It pairs a React and Tailwind CSS client with a FastAPI REST API, SQLAlchemy persistence, and PostgreSQL in the production Compose setup. SQLite is the zero-setup development default.

## What it does

- Register and sign in with short-lived JWT bearer tokens.
- Browse, search, and filter upcoming events by name, code, venue, category, time window, and price range.
- Reserve tickets with atomic inventory updates and a booking-time price snapshot.
- Pay through Razorpay Checkout: the API creates orders, verifies captured payments, releases timed-out seat holds, and handles signed webhooks and refunds.
- View bookings and cancel your own confirmed tickets before an event starts.
- Restrict event administration to addresses in server-side `ADMIN_EMAILS`; admins can create, update, and delete eligible events, and add seats.
- Preserve booking history by preventing deletion of events with bookings.
- Store records in SQLite locally or PostgreSQL in the supplied Compose deployment.

## Screenshots

See [`screenshots/homepage.png`](screenshots/homepage.png) for the running event discovery screen with demo events.

## Quick start (development)

Requires Python 3.11+ and Node.js 20+.

```powershell
# From the repository root
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
$env:ADMIN_EMAILS = "admin@example.com"
$env:JWT_SECRET = "local-development-secret-change-this-before-deploying"
py -m uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). API docs are at [http://localhost:8000/docs](http://localhost:8000/docs); health is at `/api/health`.

Register with the configured admin email (`admin@example.com`) to receive the administrator role. Registration is open, but clients cannot assign themselves a role; only exact, case-insensitive matches in the server-side `ADMIN_EMAILS` setting receive administrator access.

For a populated local demo, run `py -m app.seed_demo` after starting the API. It inserts upcoming events and is safe to rerun. The app has no default demo credentials.

To point the development browser at a remote API, set `VITE_API_URL` (for example, `http://localhost:8000`) in `frontend/.env.local`.

## Production with Docker Compose

Copy `.env.example` to `.env`, generate a new random JWT secret, and set a strong PostgreSQL password. Generate a secret with Python:

```powershell
py -c "import secrets; print(secrets.token_urlsafe(48))"
```

Set `JWT_SECRET`, `POSTGRES_PASSWORD`, and `ADMIN_EMAILS` in `.env`, then start:

```powershell
docker compose up --build -d
```

The SPA is available at [http://localhost:8080](http://localhost:8080). Nginx serves the SPA and proxies `/api` to the API service. PostgreSQL data is persisted in `postgres_data`. This Compose setup is a deployment starting point; a real rollout should add managed backups, monitoring, HTTPS, secret rotation, and database migrations.

## Razorpay payments

Use Razorpay **Test Mode** first. Set `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` as server-side environment variables; never place the key secret or webhook secret in frontend variables or source control. For the deployed demo, add them under the `gatheround-api` service in Render's Environment settings. The key ID can use a `rzp_test_...` key for test checkout. Set a webhook in Razorpay to `https://gatheround-api-6k2n.onrender.com/api/payments/webhook`, subscribe to `payment.captured`, and use the same webhook secret in Render. After saving the environment values, redeploy the API. Switch to live keys only after the Razorpay account is activated and the end-to-end payment/refund flow is verified.

The client holds seats for 15 minutes while checkout is in progress. The API confirms bookings only after it verifies the checkout signature and confirms the payment is captured with Razorpay. The webhook is signed and deduplicated. A late payment is refunded; cancelling a paid booking requests a full refund. The development-only `/api/events/{id}/book` route remains unavailable in production.

## Deploy to Render

The root `render.yaml` defines a public static frontend, a Docker-based FastAPI service, and PostgreSQL in Singapore. Connect the GitHub repository to Render as a Blueprint to provision the stack. The Blueprint uses free plans for a demo deployment. Render free web services sleep after inactivity, and free PostgreSQL is limited to 1 GB and expires after 30 days; use paid plans for ongoing production operation and durable availability.

## Test-driven development

The backend acceptance tests use Python's `unittest` runner and FastAPI's `TestClient`:

```powershell
py -m unittest discover -s tests -v
```

`tests/test_api.py` covers registration/login, administrator access, unique event codes, booking totals, inventory, ownership, cancellation, past events, and search. The code was developed test-first: the first red run failed because the API did not exist; later runs uncovered and corrected API response and conflict expectations. Results are recorded in `TEST_REPORT.md`.

Check the production frontend bundle with:

```powershell
cd frontend
npm install
npm run build
```

## API overview

All routes start with `/api`. Registration, login, and event discovery are public. Booking history and actions require `Authorization: Bearer <token>`. Event administration requires the configured admin role.

| Method | Path | Access | Purpose |
| --- | --- | --- | --- |
| POST | `/auth/register` | Public | Create an account and issue a JWT |
| POST | `/auth/login` | Public | Authenticate and issue a JWT |
| GET | `/auth/me` | Signed in | Read the current account |
| GET | `/events` | Public | List upcoming events |
| GET | `/events/search` | Public | Filter by `q`, `name`, `venue`, `category`, `starts_after`, `starts_before`, `min_price`, and `max_price` |
| POST | `/events` | Admin | Create an event |
| PUT | `/events/{id}` | Admin | Update an event |
| DELETE | `/events/{id}` | Admin | Delete an event without booking history |
| POST | `/events/{id}/orders` | Signed in | Hold seats and create a Razorpay order (`{"tickets": 2}`) |
| POST | `/payments/verify` | Signed in | Verify a Checkout payment and confirm the booking |
| POST | `/payments/webhook` | Razorpay signature | Process captured payment notifications |
| POST | `/events/{id}/add-seats` | Admin | Increase inventory (`{"seats": 50}`) |
| GET | `/bookings/me` | Signed in | List the current user's bookings |
| POST | `/bookings/{id}/cancel` | Booking owner | Cancel before the event begins |

## Design and operational notes

- Inventory decrement and cancellation use conditional SQL updates in transactions, preventing oversells and duplicate seat returns under concurrency.
- Prices use fixed decimal precision, and each booking keeps the price charged when it was made.
- Event codes are case-insensitively unique at the application and database index level.
- Passwords are hashed; JWT secret, token lifetime, database URL, administrator emails, and CORS origins are environment-configurable.
- Inputs are bounded, event times require timezones, SQLite enforces foreign keys, and list endpoints cap pagination.
- `Base.metadata.create_all` bootstraps an empty database. The payment integration includes additive startup changes for its new booking columns; for future production schema evolution, introduce Alembic migrations.

## My AI Usage

I used OpenAI Codex as an AI coding assistant for this assessment. I asked it to review the supplied assessment, draft backend acceptance tests before implementation, implement the FastAPI and React application, and help write setup and operational documentation. I used test runs to catch behavior mismatches during development and adjusted the API and test expectations to match the business rules.

AI assistance sped up scaffolding and helped align the API, interface, and documentation. It can still make incorrect assumptions, so test results and direct code review are needed to check generated work. I should be able to explain the booking transaction, authorization model, inventory rules, database schema, and remaining deployment work in an interview. The visible conversation transcript captured for this assessment is in `prompts/codex-chat.md`; this environment does not provide an exact chat-export feature.

AI-assisted commits use the required `Co-authored-by: OpenAI Codex <AI@users.noreply.github.com>` trailer.

## Assessment scope and remaining submission steps

This project implements the core booking requirements and provides local/Compose run instructions. Before assessment submission, review any personal reflection text, configure production secrets, and create and verify a Git bundle if you need an offline submission. The public repository is fresh for this assessment.
