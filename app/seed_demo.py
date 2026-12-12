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
        ("MONSOON-MELODIES", "Monsoon Melodies", "The Blue Room", "concert", 6, "An acoustic set of new voices, old favorites, and songs made for a rainy evening.", "899.00", 96),
        ("TABLE-FOR-TWO", "A Table for Two Hundred", "Pepper & Pine", "food", 9, "A generous shared feast with seasonal plates from neighborhood kitchens.", "1250.00", 72),
        ("PAPER-GARDEN", "The Paper Garden", "Gallery 22", "theatre", 11, "A hands-on printmaking afternoon for curious minds and first-time makers.", "550.00", 40),
        ("WALK-WITH-US", "Walk With Us: Old Town Stories", "Clocktower Square", "conference", 14, "A local storyteller leads a small-group walk through lanes, legends, and hidden courtyards.", "350.00", 28),
        ("OPEN-AIR-CINEMA", "Open-Air Cinema Club", "Terrace at The Foundry", "theatre", 18, "A rooftop film night with a short local opener, popcorn, and a skyline seat.", "700.00", 110),
        ("SUNDAY-MARKET", "Sunday Market & Slow Brunch", "Mango Tree Courtyard", "food", 21, "Meet independent makers, linger over brunch, and bring home something lovely.", "600.00", 85),
        ("STORY-SALON", "The Story Salon", "The Reading Room", "conference", 25, "An intimate evening of live storytelling, thoughtful conversation, and warm tea.", "499.00", 52),
        ("CITY-COURT", "City Court: Open-Air Basketball", "Indiranagar Sports Park", "sports", 7, "A friendly 3-on-3 evening tournament with music, local teams, and room to cheer.", "250.00", 64),
        ("TRAIL-TOGETHER", "Trail Together: Sunrise 5K", "Cubbon Park North Gate", "sports", 23, "A welcoming community run with a guided warm-up, route marshals, and breakfast at the finish.", "199.00", 120),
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
