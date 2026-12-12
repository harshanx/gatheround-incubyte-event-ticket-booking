"""Insert a small set of future events for local UI demonstrations."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import Event


def seed():
    Base.metadata.create_all(bind=engine)
    now = datetime.now(timezone.utc)
    examples = [
        ("AFTERGLOW-01", "Afterglow Sessions", "The Glasshouse", "concert", 3, "An intimate evening of live music, warm light, and a room full of good people.", "1499.00", 140),
        ("SUNDAY-TABLE", "The Sunday Table", "Common Ground Kitchen", "food", 5, "A long-table supper made for sharing stories and a second helping.", "1850.00", 48),
        ("OPEN-STUDIO", "Open Studio: Print & Play", "Workshop 17", "theatre", 8, "Meet the makers, try the presses, and take a small piece of the city home.", "650.00", 65),
        ("CITY-AT-DAWN", "The City at Dawn", "Lakeside Promenade", "conference", 12, "A slow morning walk with a local guide and breakfast at the finish.", "450.00", 32),
        ("NIGHT-FIELD", "Night Field Sessions", "Riverside Commons", "concert", 16, "Outdoor sounds, open skies, and no rush to be anywhere else.", "1100.00", 210),
    ]
    with SessionLocal() as db:
        added = 0
        for code, name, venue, category, days, description, price, seats in examples:
            if db.scalar(select(Event.id).where(Event.code == code)):
                continue
            db.add(Event(code=code, name=name, venue=venue, category=category,
                         starts_at=(now + timedelta(days=days)).replace(tzinfo=None),
                         description=description, price=Decimal(price), seats_available=seats))
            added += 1
        db.commit()
        print(f"Added {added} demo events.")


if __name__ == "__main__":
    seed()
