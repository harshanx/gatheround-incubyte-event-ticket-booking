from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class RegisterRequest(Credentials):
    name: str = Field(min_length=2, max_length=100)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserResponse"


class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    is_admin: bool
    model_config = ConfigDict(from_attributes=True)


class EventInput(BaseModel):
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    name: str = Field(min_length=2, max_length=160)
    venue: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=40)
    starts_at: datetime
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    seats_available: int = Field(ge=0, le=2_000_000)
    description: str = Field(default="", max_length=4000)

    @field_validator("starts_at")
    @classmethod
    def require_timezone(cls, value: datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("starts_at must include a timezone")
        return value


class EventUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=32, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    name: str | None = Field(default=None, min_length=2, max_length=160)
    venue: str | None = Field(default=None, min_length=2, max_length=160)
    category: str | None = Field(default=None, min_length=2, max_length=40)
    starts_at: datetime | None = None
    price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    seats_available: int | None = Field(default=None, ge=0, le=2_000_000)
    description: str | None = Field(default=None, max_length=4000)


class EventResponse(BaseModel):
    id: int
    code: str
    name: str
    venue: str
    category: str
    starts_at: datetime
    price: Decimal
    seats_available: int
    description: str
    model_config = ConfigDict(from_attributes=True)


class BookingRequest(BaseModel):
    tickets: int = Field(ge=1, le=10000)


class AddSeatsRequest(BaseModel):
    seats: int = Field(ge=1, le=2_000_000)


class BookingResponse(BaseModel):
    id: int
    event_id: int
    event_name: str
    event_code: str
    event_starts_at: datetime
    venue: str
    tickets: int
    total_price: Decimal
    booked_at: datetime
    status: Literal["pending", "confirmed", "cancelled"]


class PaymentVerificationRequest(BaseModel):
    booking_id: int = Field(gt=0)
    razorpay_order_id: str = Field(min_length=8, max_length=64)
    razorpay_payment_id: str = Field(min_length=8, max_length=64)
    razorpay_signature: str = Field(min_length=64, max_length=128)


class PaymentOrderResponse(BaseModel):
    booking_id: int
    order_id: str
    amount: int
    currency: Literal["INR"] = "INR"
    key_id: str
