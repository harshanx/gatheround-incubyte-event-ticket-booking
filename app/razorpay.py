"""Small server-side Razorpay Orders and Payments API client."""
import base64
import hashlib
import hmac
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

API_BASE = "https://api.razorpay.com/v1"


def credentials() -> tuple[str, str]:
    key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    if not key_id or not key_secret:
        raise RuntimeError("Razorpay is not configured")
    return key_id, key_secret


def is_configured() -> bool:
    return bool(os.getenv("RAZORPAY_KEY_ID", "").strip() and os.getenv("RAZORPAY_KEY_SECRET", "").strip())


def _request(method: str, path: str, payload: dict | None = None) -> dict:
    key_id, key_secret = credentials()
    auth = base64.b64encode(f"{key_id}:{key_secret}".encode()).decode()
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(f"{API_BASE}{path}", data=body, method=method,
                      headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=12) as response:
            return json.loads(response.read())
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        # Keep provider payloads out of logs and customer-facing errors.
        raise RuntimeError("Razorpay request failed") from exc


def create_order(amount: int, receipt: str, notes: dict[str, str]) -> dict:
    return _request("POST", "/orders", {"amount": amount, "currency": "INR", "receipt": receipt, "notes": notes})


def fetch_payment(payment_id: str) -> dict:
    return _request("GET", f"/payments/{payment_id}")


def refund_payment(payment_id: str, amount: int) -> dict:
    # Reconcile an earlier refund before creating another one. This protects
    # the browser callback and webhook from refunding the same late payment twice.
    refunds = _request("GET", f"/payments/{payment_id}/refunds")
    items = refunds.get("items", []) if isinstance(refunds, dict) else []
    for refund in items:
        if refund.get("status") in {"processed", "pending"} and refund.get("amount", 0) >= amount:
            return refund
    return _request("POST", f"/payments/{payment_id}/refund", {"amount": amount})


def verify_checkout_signature(order_id: str, payment_id: str, signature: str) -> bool:
    secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def verify_webhook_signature(raw_body: bytes, signature: str) -> bool:
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
