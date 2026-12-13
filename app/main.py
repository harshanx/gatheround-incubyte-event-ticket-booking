from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import func, inspect, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.database import Base, engine, get_db
from app.models import Booking, Event, PaymentWebhookEvent, User, utc_now
from app.schemas import AddSeatsRequest, BookingRequest, BookingResponse, Credentials, EventInput, EventResponse, EventUpdate, PaymentOrderResponse, PaymentVerificationRequest, RegisterRequest, TokenResponse, UserResponse
from app import razorpay

JWT_SECRET = os.getenv("JWT_SECRET", "local-development-secret-change-this-before-deploying")
if os.getenv("APP_ENV", "development").lower() == "production" and not os.getenv("JWT_SECRET"):
    raise RuntimeError("JWT_SECRET must be set in production")
if len(JWT_SECRET) < 32:
    raise RuntimeError("JWT_SECRET must contain at least 32 characters")
JWT_ALGORITHM = "HS256"
TOKEN_MINUTES = int(os.getenv("TOKEN_TTL_MINUTES", "60"))
ADMIN_EMAILS = {email.strip().lower() for email in os.getenv("ADMIN_EMAILS", "").split(",") if email.strip()}
passwords = CryptContext(schemes=["pbkdf2_sha256"], pbkdf2_sha256__default_rounds=310_000, deprecated="auto")

app = FastAPI(title="Gatheround API", version="1.0.0", description="A persistent event ticket booking API.")
origins = [item.strip() for item in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if item.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False, allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])


@app.on_event("startup")
def create_tables():
    Base.metadata.create_all(bind=engine)
    # create_all does not add columns to an existing assessment database.
    with engine.begin() as connection:
        columns = {column["name"] for column in inspect(connection).get_columns("bookings")}
        timestamp_type = "TIMESTAMP" if engine.dialect.name == "postgresql" else "DATETIME"
        for name, sql_type in (("razorpay_order_id", "VARCHAR(64)"), ("razorpay_payment_id", "VARCHAR(64)"), ("payment_expires_at", timestamp_type)):
            if name not in columns:
                connection.execute(text(f"ALTER TABLE bookings ADD COLUMN {name} {sql_type}"))
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_bookings_razorpay_order ON bookings (razorpay_order_id)"))
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_bookings_razorpay_payment ON bookings (razorpay_payment_id)"))
    if os.getenv("SEED_DEMO_EVENTS", "").lower() == "true":
        from app.seed_demo import seed
        seed()


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def stored_time(value: datetime) -> datetime:
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def output_time(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def event_output(event: Event) -> dict:
    return {"id": event.id, "code": event.code, "name": event.name, "venue": event.venue, "category": event.category,
            "starts_at": output_time(event.starts_at), "price": event.price, "seats_available": event.seats_available, "description": event.description}


def booking_output(booking: Booking) -> dict:
    return {"id": booking.id, "event_id": booking.event_id, "event_name": booking.event.name, "event_code": booking.event.code,
            "event_starts_at": output_time(booking.event.starts_at), "venue": booking.event.venue, "tickets": booking.tickets,
            "total_price": booking.total_price, "booked_at": output_time(booking.booked_at), "status": booking.status}


def issue_token(user: User) -> str:
    expiry = now_utc() + timedelta(minutes=TOKEN_MINUTES)
    return jwt.encode({"sub": str(user.id), "exp": expiry, "role": "admin" if user.is_admin else "user"}, JWT_SECRET, algorithm=JWT_ALGORITHM)


from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
bearer = HTTPBearer(auto_error=False)


def authenticated_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="A valid bearer token is required", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = int(payload.get("sub", ""))
    except (JWTError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Invalid or expired access token", headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Account no longer exists")
    return user


def admin_user(user: User = Depends(authenticated_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Administrator access is required")
    return user


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    return {"status": "ok"}


@app.post("/api/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    email = str(body.email).strip().lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(name=body.name.strip(), email=email, password_hash=passwords.hash(body.password), is_admin=email in ADMIN_EMAILS)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    db.refresh(user)
    return {"access_token": issue_token(user), "user": user}


@app.post("/api/auth/login", response_model=TokenResponse)
def login(body: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == str(body.email).strip().lower()))
    if user is None or not passwords.verify(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    return {"access_token": issue_token(user), "user": user}


@app.get("/api/auth/me", response_model=UserResponse)
def me(user: User = Depends(authenticated_user)):
    return user


def duplicate_code(db: Session, code: str, except_id: int | None = None) -> bool:
    stmt = select(Event.id).where(func.lower(Event.code) == code.lower())
    if except_id is not None:
        stmt = stmt.where(Event.id != except_id)
    return db.scalar(stmt) is not None


@app.post("/api/events", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
def create_event(body: EventInput, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    if duplicate_code(db, body.code):
        raise HTTPException(status_code=409, detail="Event code is already in use")
    event = Event(**body.model_dump(exclude={"starts_at"}), starts_at=stored_time(body.starts_at))
    db.add(event)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Event code is already in use")
    db.refresh(event)
    return event_output(event)


@app.get("/api/events", response_model=list[EventResponse])
def list_events(db: Session = Depends(get_db), limit: int = Query(default=100, ge=1, le=250), offset: int = Query(default=0, ge=0)):
    expire_pending_holds(db)
    rows = db.scalars(select(Event).where(Event.starts_at >= utc_now()).order_by(Event.starts_at).offset(offset).limit(limit)).all()
    return [event_output(item) for item in rows]


@app.get("/api/events/search", response_model=list[EventResponse])
def search_events(q: str | None = None, name: str | None = None, venue: str | None = None, category: str | None = None,
                  starts_after: datetime | None = None, starts_before: datetime | None = None, min_price: Decimal | None = Query(default=None, ge=0),
                  max_price: Decimal | None = Query(default=None, ge=0), limit: int = Query(default=100, ge=1, le=250),
                  offset: int = Query(default=0, ge=0), db: Session = Depends(get_db)):
    expire_pending_holds(db)
    stmt = select(Event).where(Event.starts_at >= utc_now())
    for column, value in [(Event.name, name), (Event.venue, venue), (Event.category, category)]:
        if value:
            stmt = stmt.where(column.ilike(f"%{value.strip()}%"))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(Event.name.ilike(pattern), Event.venue.ilike(pattern), Event.category.ilike(pattern), Event.code.ilike(pattern)))
    if starts_after:
        if starts_after.tzinfo is None:
            raise HTTPException(status_code=422, detail="starts_after must include a timezone")
        stmt = stmt.where(Event.starts_at >= stored_time(starts_after))
    if starts_before:
        if starts_before.tzinfo is None:
            raise HTTPException(status_code=422, detail="starts_before must include a timezone")
        stmt = stmt.where(Event.starts_at <= stored_time(starts_before))
    if min_price is not None:
        stmt = stmt.where(Event.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Event.price <= max_price)
    rows = db.scalars(stmt.order_by(Event.starts_at).offset(offset).limit(limit)).all()
    return [event_output(item) for item in rows]


@app.put("/api/events/{event_id}", response_model=EventResponse)
def update_event(event_id: int, body: EventUpdate, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    changes = body.model_dump(exclude_unset=True)
    if "starts_at" in changes:
        value = changes["starts_at"]
        if value is None or value.tzinfo is None or value.utcoffset() is None:
            raise HTTPException(status_code=422, detail="starts_at must include a timezone")
        changes["starts_at"] = stored_time(value)
    if changes.get("code") and duplicate_code(db, changes["code"], event_id):
        raise HTTPException(status_code=409, detail="Event code is already in use")
    if "seats_available" in changes:
        reserved = db.scalar(select(func.coalesce(func.sum(Booking.tickets), 0)).where(Booking.event_id == event_id, Booking.status == "confirmed"))
        if changes["seats_available"] < reserved:
            raise HTTPException(status_code=409, detail=f"Available seats cannot be lower than {reserved} already-booked tickets")
    for key, value in changes.items():
        if key == "name" or key == "venue" or key == "category" or key == "code" or key == "description":
            value = value.strip() if isinstance(value, str) else value
        setattr(event, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Event code is already in use")
    db.refresh(event)
    return event_output(event)


@app.delete("/api/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(event_id: int, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    if db.scalar(select(Booking.id).where(Booking.event_id == event_id).limit(1)):
        raise HTTPException(status_code=409, detail="Events with booking history cannot be deleted")
    db.delete(event)
    db.commit()


@app.post("/api/events/{event_id}/book", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def book_event(event_id: int, body: BookingRequest, db: Session = Depends(get_db), user: User = Depends(authenticated_user)):
    if os.getenv("APP_ENV", "development").lower() == "production":
        raise HTTPException(status_code=410, detail="Use Razorpay checkout to complete a booking")
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    if output_time(event.starts_at) <= now_utc():
        raise HTTPException(status_code=409, detail="This event has already started")
    reserved = db.execute(update(Event).where(Event.id == event_id, Event.seats_available >= body.tickets).values(seats_available=Event.seats_available - body.tickets))
    if reserved.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Not enough seats are available")
    booking = Booking(user_id=user.id, event_id=event_id, tickets=body.tickets, total_price=Decimal(event.price) * body.tickets, status="confirmed")
    db.add(booking)
    db.commit()
    db.refresh(booking)
    db.refresh(event)
    return booking_output(booking)


def expire_pending_holds(db: Session):
    now = stored_time(now_utc())
    expired = db.scalars(select(Booking).where(Booking.status == "pending", Booking.payment_expires_at <= now)).all()
    for booking in expired:
        changed = db.execute(update(Booking).where(Booking.id == booking.id, Booking.status == "pending").values(status="cancelled"))
        if changed.rowcount == 1:
            db.execute(update(Event).where(Event.id == booking.event_id).values(seats_available=Event.seats_available + booking.tickets))
    if expired:
        db.commit()


def payment_amount_paise(booking: Booking) -> int:
    return int(Decimal(booking.total_price) * 100)


def verify_captured_payment(db: Session, booking: Booking, payment: dict):
    expected_amount = payment_amount_paise(booking)
    if payment.get("order_id") != booking.razorpay_order_id or payment.get("amount") != expected_amount or payment.get("currency") != "INR":
        raise HTTPException(status_code=400, detail="Payment details do not match this booking")
    if payment.get("status") != "captured":
        raise HTTPException(status_code=409, detail="Payment has not been captured yet")
    if booking.status == "confirmed":
        if booking.razorpay_payment_id == payment.get("id"):
            return
        raise HTTPException(status_code=409, detail="This booking already has a different confirmed payment")
    if booking.status != "pending":
        try:
            razorpay.refund_payment(payment["id"], expected_amount)
        except RuntimeError:
            raise HTTPException(status_code=502, detail="Payment was captured after the reservation expired; automatic refund could not be started. Contact support.")
        raise HTTPException(status_code=409, detail="The reservation expired after payment; a full refund has been initiated")
    if output_time(booking.event.starts_at) <= now_utc():
        try:
            razorpay.refund_payment(payment["id"], expected_amount)
        except RuntimeError:
            raise HTTPException(status_code=502, detail="The event has started; automatic refund could not be started. Contact support.")
        raise HTTPException(status_code=409, detail="The event has started; a full refund has been initiated")
    booking.status = "confirmed"
    booking.razorpay_payment_id = payment["id"]
    booking.payment_expires_at = None
    db.commit()
    db.refresh(booking)


@app.post("/api/events/{event_id}/orders", response_model=PaymentOrderResponse, status_code=status.HTTP_201_CREATED)
def create_payment_order(event_id: int, body: BookingRequest, db: Session = Depends(get_db), user: User = Depends(authenticated_user)):
    if not razorpay.is_configured():
        raise HTTPException(status_code=503, detail="Online payments are not configured yet")
    expire_pending_holds(db)
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    if output_time(event.starts_at) <= now_utc():
        raise HTTPException(status_code=409, detail="This event has already started")
    total = Decimal(event.price) * body.tickets
    amount_paise = int(total * 100)
    if amount_paise < 100:
        raise HTTPException(status_code=422, detail="Razorpay requires a minimum payment of ₹1.00")
    reserved = db.execute(update(Event).where(Event.id == event_id, Event.seats_available >= body.tickets).values(seats_available=Event.seats_available - body.tickets))
    if reserved.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Not enough seats are available")
    booking = Booking(user_id=user.id, event_id=event_id, tickets=body.tickets, total_price=total,
                      status="pending", payment_expires_at=stored_time(now_utc() + timedelta(minutes=15)))
    db.add(booking)
    db.commit()
    db.refresh(booking)
    try:
        order = razorpay.create_order(amount_paise, f"gatheround-{booking.id}", {"booking_id": str(booking.id), "event_code": event.code})
        if order.get("amount") != amount_paise or order.get("currency") != "INR" or not order.get("id"):
            raise RuntimeError("Razorpay returned an unexpected order")
    except RuntimeError:
        db.execute(update(Booking).where(Booking.id == booking.id, Booking.status == "pending").values(status="cancelled"))
        db.execute(update(Event).where(Event.id == event_id).values(seats_available=Event.seats_available + body.tickets))
        db.commit()
        raise HTTPException(status_code=502, detail="Could not start payment. Please try again.")
    booking.razorpay_order_id = order["id"]
    db.commit()
    return {"booking_id": booking.id, "order_id": order["id"], "amount": amount_paise,
            "currency": "INR", "key_id": os.getenv("RAZORPAY_KEY_ID", "").strip()}


@app.post("/api/payments/verify", response_model=BookingResponse)
def verify_payment(body: PaymentVerificationRequest, db: Session = Depends(get_db), user: User = Depends(authenticated_user)):
    booking = db.scalar(select(Booking).options(joinedload(Booking.event)).where(
        Booking.id == body.booking_id, Booking.user_id == user.id))
    if booking is None or not booking.razorpay_order_id or booking.razorpay_order_id != body.razorpay_order_id:
        raise HTTPException(status_code=404, detail="Payment order not found")
    if not razorpay.verify_checkout_signature(booking.razorpay_order_id, body.razorpay_payment_id, body.razorpay_signature):
        raise HTTPException(status_code=400, detail="Payment signature could not be verified")
    try:
        payment = razorpay.fetch_payment(body.razorpay_payment_id)
    except RuntimeError:
        raise HTTPException(status_code=502, detail="Could not verify payment status with Razorpay")
    verify_captured_payment(db, booking, payment)
    return booking_output(booking)


@app.post("/api/payments/webhook")
async def razorpay_webhook(request: Request, db: Session = Depends(get_db)):
    raw_body = await request.body()
    signature = request.headers.get("X-Razorpay-Signature", "")
    event_id = request.headers.get("X-Razorpay-Event-Id", "")
    if not razorpay.verify_webhook_signature(raw_body, signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    if not event_id:
        raise HTTPException(status_code=400, detail="Missing webhook event id")
    if db.scalar(select(PaymentWebhookEvent.id).where(PaymentWebhookEvent.event_id == event_id)):
        return {"received": True, "duplicate": True}
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid webhook payload")
    db.add(PaymentWebhookEvent(event_id=event_id))
    try:
        if payload.get("event") == "payment.captured":
            payment = payload.get("payload", {}).get("payment", {}).get("entity", {})
            order_id = payment.get("order_id")
            booking = db.scalar(select(Booking).options(joinedload(Booking.event)).where(Booking.razorpay_order_id == order_id)) if order_id else None
            if booking is not None:
                verify_captured_payment(db, booking, payment)
        db.commit()
    except HTTPException as exc:
        db.rollback()
        if exc.status_code == 409 and "refund has been initiated" in str(exc.detail):
            db.add(PaymentWebhookEvent(event_id=event_id))
            db.commit()
            return {"received": True, "refunded": True}
        raise
    except IntegrityError:
        db.rollback()
        return {"received": True, "duplicate": True}
    return {"received": True}


@app.post("/api/events/{event_id}/add-seats", response_model=EventResponse)
def add_seats(event_id: int, body: AddSeatsRequest, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    result = db.execute(update(Event).where(Event.id == event_id, Event.seats_available <= 2_000_000 - body.seats).values(seats_available=Event.seats_available + body.seats))
    if result.rowcount != 1:
        db.rollback()
        if db.get(Event, event_id) is None:
            raise HTTPException(status_code=404, detail="Event not found")
        raise HTTPException(status_code=409, detail="Available seat inventory cannot exceed 2,000,000")
    db.commit()
    event = db.get(Event, event_id)
    return event_output(event)


@app.get("/api/bookings/me", response_model=list[BookingResponse])
def my_bookings(db: Session = Depends(get_db), user: User = Depends(authenticated_user)):
    expire_pending_holds(db)
    rows = db.scalars(select(Booking).options(joinedload(Booking.event)).where(Booking.user_id == user.id).order_by(Booking.booked_at.desc())).all()
    return [booking_output(item) for item in rows]


@app.post("/api/bookings/{booking_id}/cancel", response_model=BookingResponse)
def cancel_booking(booking_id: int, db: Session = Depends(get_db), user: User = Depends(authenticated_user)):
    booking = db.scalar(select(Booking).options(joinedload(Booking.event)).where(Booking.id == booking_id))
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.user_id != user.id:
        raise HTTPException(status_code=403, detail="You can only cancel your own bookings")
    if booking.status != "confirmed":
        raise HTTPException(status_code=409, detail="This booking has already been cancelled")
    if output_time(booking.event.starts_at) <= now_utc():
        raise HTTPException(status_code=409, detail="Bookings cannot be cancelled after an event has started")
    if booking.razorpay_payment_id:
        try:
            razorpay.refund_payment(booking.razorpay_payment_id, payment_amount_paise(booking))
        except RuntimeError:
            raise HTTPException(status_code=502, detail="Could not start the ticket refund. Please try again or contact support.")
    changed = db.execute(update(Booking).where(Booking.id == booking_id, Booking.status == "confirmed").values(status="cancelled"))
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="This booking has already been cancelled")
    db.execute(update(Event).where(Event.id == booking.event_id).values(seats_available=Event.seats_available + booking.tickets))
    db.commit()
    db.refresh(booking)
    return booking_output(booking)
