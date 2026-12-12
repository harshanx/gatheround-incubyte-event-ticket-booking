"""Acceptance tests for the ticket booking rules (written before the API)."""
import os
import tempfile
import unittest
from decimal import Decimal
from datetime import datetime, timedelta, timezone

_db = tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False)
_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_db.name}"
os.environ["JWT_SECRET"] = "test-only-secret-with-enough-entropy"
os.environ["ADMIN_EMAILS"] = "admin@example.com"

from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import Booking, Event, User


class BookingApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.client.__enter__()

    def setUp(self):
        with SessionLocal() as db:
            db.query(Booking).delete()
            db.query(Event).delete()
            db.query(User).delete()
            db.commit()
        self.admin = self.register("admin@example.com")
        self.user = self.register("guest@example.com")
        self.event = self.create_event(self.admin, code=f"EV-{id(self)}")

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        try:
            os.unlink(_db.name)
        except OSError:
            pass

    def register(self, email):
        response = self.client.post("/api/auth/register", json={"name": "Test User", "email": email, "password": "correct-horse-battery"})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["access_token"]

    def create_event(self, token, code, *, starts=None, seats=5, price=25):
        response = self.client.post("/api/events", headers=self.auth(token), json={
            "code": code, "name": "Autumn Sessions", "venue": "The Foundry", "category": "concert",
            "starts_at": (starts or datetime.now(timezone.utc) + timedelta(days=10)).isoformat(),
            "price": price, "seats_available": seats, "description": "An evening of live music",
        })
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    @staticmethod
    def auth(token):
        return {"Authorization": f"Bearer {token}"}

    def test_registration_and_login_issue_bearer_token(self):
        response = self.client.post("/api/auth/login", json={"email": "guest@example.com", "password": "correct-horse-battery"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["access_token"])

    def test_only_admin_can_create_event_and_event_code_is_unique(self):
        self.assertEqual(self.client.post("/api/events", headers=self.auth(self.user), json={}).status_code, 403)
        response = self.client.post("/api/events", headers=self.auth(self.admin), json={
            "code": self.event["code"], "name": "Duplicate", "venue": "Hall", "category": "concert",
            "starts_at": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(), "price": 10, "seats_available": 1,
        })
        self.assertEqual(response.status_code, 409)

    def test_booking_reserves_inventory_and_snapshots_total(self):
        response = self.client.post(f"/api/events/{self.event['id']}/book", headers=self.auth(self.user), json={"tickets": 2})
        self.assertEqual(response.status_code, 201, response.text)
        booking = response.json()
        self.assertEqual(Decimal(booking["total_price"]), Decimal("50.00"))
        self.assertEqual(self.client.get("/api/events").json()[0]["seats_available"], 3)

    def test_invalid_or_excess_tickets_do_not_consume_inventory(self):
        for tickets in [0, -1, 1.5, 6]:
            response = self.client.post(f"/api/events/{self.event['id']}/book", headers=self.auth(self.user), json={"tickets": tickets})
            self.assertIn(response.status_code, [400, 409, 422])
        event = self.client.get("/api/events").json()[0]
        self.assertEqual(event["seats_available"], 5)

    def test_cancellation_returns_seats_once_and_requires_owner(self):
        booking = self.client.post(f"/api/events/{self.event['id']}/book", headers=self.auth(self.user), json={"tickets": 2}).json()
        other = self.register("other@example.com")
        self.assertEqual(self.client.post(f"/api/bookings/{booking['id']}/cancel", headers=self.auth(other)).status_code, 403)
        self.assertEqual(self.client.post(f"/api/bookings/{booking['id']}/cancel", headers=self.auth(self.user)).status_code, 200)
        self.assertEqual(self.client.post(f"/api/bookings/{booking['id']}/cancel", headers=self.auth(self.user)).status_code, 409)
        self.assertEqual(self.client.get("/api/events").json()[0]["seats_available"], 5)

    def test_past_events_cannot_be_booked_or_cancelled(self):
        past_event = self.create_event(self.admin, f"PAST-{id(self)}", starts=datetime.now(timezone.utc)-timedelta(days=1))
        self.assertEqual(self.client.post(f"/api/events/{past_event['id']}/book", headers=self.auth(self.user), json={"tickets": 1}).status_code, 409)

    def test_search_filters_events(self):
        response = self.client.get("/api/events/search", params={"q": "Autumn", "category": "concert", "min_price": 20, "max_price": 30})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any(event["id"] == self.event["id"] for event in response.json()))

    def test_admin_can_add_seats_but_guests_cannot(self):
        denied = self.client.post(f"/api/events/{self.event['id']}/add-seats", headers=self.auth(self.user), json={"seats": 3})
        self.assertEqual(denied.status_code, 403)
        response = self.client.post(f"/api/events/{self.event['id']}/add-seats", headers=self.auth(self.admin), json={"seats": 3})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["seats_available"], 8)

    def test_update_rejects_case_insensitive_duplicate_code_and_seats_below_booked(self):
        other = self.create_event(self.admin, f"OTHER-{id(self)}", seats=4)
        booked = self.client.post(f"/api/events/{other['id']}/book", headers=self.auth(self.user), json={"tickets": 2})
        self.assertEqual(booked.status_code, 201)
        collision = self.client.put(f"/api/events/{other['id']}", headers=self.auth(self.admin), json={"code": self.event["code"].lower()})
        self.assertEqual(collision.status_code, 409)
        below_reserved = self.client.put(f"/api/events/{other['id']}", headers=self.auth(self.admin), json={"seats_available": 1})
        self.assertEqual(below_reserved.status_code, 409)

    def test_event_with_booking_history_cannot_be_deleted(self):
        booked = self.client.post(f"/api/events/{self.event['id']}/book", headers=self.auth(self.user), json={"tickets": 1})
        self.assertEqual(booked.status_code, 201)
        response = self.client.delete(f"/api/events/{self.event['id']}", headers=self.auth(self.admin))
        self.assertEqual(response.status_code, 409)

    def test_cancellation_after_event_starts_is_rejected(self):
        booking = self.client.post(f"/api/events/{self.event['id']}/book", headers=self.auth(self.user), json={"tickets": 1}).json()
        with SessionLocal() as db:
            event = db.get(Event, self.event["id"])
            event.starts_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()
        response = self.client.post(f"/api/bookings/{booking['id']}/cancel", headers=self.auth(self.user))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.client.get("/api/events").json(), [])

    def test_booking_requires_authentication(self):
        response = self.client.post(f"/api/events/{self.event['id']}/book", json={"tickets": 1})
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
