"""Run the API on a local, seeded database. Never reads backend/.env, so never touches Neon, real Cloudinary or email.
Uploading a new photo does not work here (there is no Cloudinary); post without photos, or use the seeded ones.

    cd backend && docker compose up -d && cd ..
    .venv\\Scripts\\python scripts\\dev\\local.py            # start the API on :8000 (seeds the first time)
    .venv\\Scripts\\python scripts\\dev\\local.py --reset    # wipe the seed database and fill it again

The database is `infyexchange_seed` inside the local Postgres from backend/docker-compose.yml, so the ordinary
local database is left alone. Every account's password is in PASSWORD below. Emails print to the console.
Photos are Unsplash links. Settings come only from this file: the process starts outside backend/, so the
.env there (production credentials) is never read.
"""

import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
SERVER = "postgresql+psycopg://postgres:postgres@127.0.0.1:5432"
DB_NAME = "infyexchange_seed"
PASSWORD = "pass@1234"

# Set, not "setdefault": whatever the shell holds, this script only ever talks to the local database.
os.environ.update(
    ENVIRONMENT="development",
    DATABASE_URL=f"{SERVER}/{DB_NAME}",
    DATABASE_URL_UNPOOLED=f"{SERVER}/{DB_NAME}",
    SECRET_KEY="local-seed-secret-not-for-production",
    CORS_ORIGINS="http://127.0.0.1:5173,http://localhost:5173",
    ALLOWED_EMAIL_DOMAINS="example.com,gmail.com",
    EMAIL_PROVIDER="console",
    EMAIL_API_KEY="",
    SENDER_EMAIL="",
    ADMIN_EMAIL="",
    GOOGLE_CLIENT_ID="",
    CLOUDINARY_CLOUD_NAME="local-only",
    CLOUDINARY_API_KEY="local-only",
    CLOUDINARY_API_SECRET="local-only",
    FRONTEND_BASE_URL="http://127.0.0.1:5173",
)

os.chdir(ROOT)  # no .env here, so nothing else is picked up
sys.path.insert(0, str(BACKEND))

from sqlalchemy import create_engine, inspect, select, text  # noqa: E402


def prepare_database(reset: bool) -> None:
    admin = create_engine(f"{SERVER}/postgres", isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            if reset:
                conn.execute(text(f'DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)'))
            if not conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": DB_NAME}):
                # template0: the Alpine image's template1 can carry a collation version it cannot read back.
                conn.execute(text(f'CREATE DATABASE "{DB_NAME}" TEMPLATE template0'))
    finally:
        admin.dispose()


try:
    prepare_database("--reset" in sys.argv)
except Exception as error:  # a plain sentence beats a driver traceback
    sys.exit(f"Cannot reach the local Postgres. Run `docker compose up -d` in backend/ first.\n{type(error).__name__}")

from app.config import settings  # noqa: E402  (loaded while the working folder has no .env)

assert "127.0.0.1" in settings.database_url, "refusing to run against anything but the local database"

os.chdir(BACKEND)  # alembic.ini is here; settings are already loaded

from app.database import SessionLocal, engine  # noqa: E402
from app.models import Category, Listing, ListingImage, Need, PickupArea, User  # noqa: E402
from app.services import categories, rate_limit  # noqa: E402
from app.services.auth import hash_password  # noqa: E402
from app.services.migration import apply_migrations  # noqa: E402
from app.utils.enums import ItemCondition, ListingStatus, ListingType, NeedStatus, NeedType, UserRole  # noqa: E402

# login name, display name, admin?, role
PEOPLE = [
    ("admin1", "Asha Admin", True, UserRole.SP_L1),
    ("admin2", "Dev Admin", True, UserRole.SE),
    ("user1", "Anita Rao", False, UserRole.SE),
    ("user2", "Rahul Verma", False, UserRole.DSE),
    ("user3", "Priya Nair", False, UserRole.SP_L1),
    ("user4", "Karan Singh", False, UserRole.SE),
    ("user5", "Meera Iyer", False, UserRole.SP_L2),
    ("user6", "Arjun Das", False, UserRole.DSE),
]

SELL, RENT, LEND, FREE = ListingType.SELL, ListingType.RENT, ListingType.LEND, ListingType.GIVEAWAY
NEW, LIKE, GOOD, FAIR = ItemCondition.NEW, ItemCondition.LIKE_NEW, ItemCondition.GOOD, ItemCondition.FAIR

# title, subcategory label, type, price, unit, condition, brand, owner, area, block, photo id, description
ITEMS = [
    ("Yonex badminton racket with cover", "Badminton rackets", RENT, 60, "week", GOOD, "Yonex", "user1", "ECC", 4, "1613918431703-aa50889e3be9", "Restrung last month. Comes with the full cover."),
    ("Feather shuttlecocks, box of 10", "Shuttlecocks", SELL, 280, None, NEW, "Yonex", "user2", "Recreational Center", None, "1626224583764-f87db24ac4ea", "Sealed box, bought one too many."),
    ("Table tennis bat and two balls", "Table tennis bats", LEND, 0, None, GOOD, "Stiga", "user3", "Recreational Center", None, "1609710228159-0fa9bd7c0827", "Borrow it for the weekend, bring it back by Monday."),
    ("Season cricket ball, barely used", "Other sports gear", SELL, 150, None, LIKE, "SG", "user4", "ECC", 9, "1531415074968-036ba1b575da", "Used for two overs."),
    ("Football, size 5", "Footballs", LEND, 0, None, GOOD, "Adidas", "user5", "GEC 1", None, "1614632537190-23e4146777db", "Happy to lend for evening games."),
    ("Basketball, indoor and outdoor", "Basketballs", SELL, 550, None, GOOD, "Spalding", "user6", "GEC 2", None, "1546519638-68e109498ffc", "Good grip, holds air."),
    ("Tennis racket", "Tennis & squash rackets", RENT, 80, "week", GOOD, "Head", "user1", "ECC", 4, "1622279457486-62dcc4a431d6", "Light frame, good for beginners."),
    ("Hex dumbbells, 5 kg pair", "Dumbbells", SELL, 1400, None, LIKE, None, "user2", "ECC", 14, "1638536532686-d610adfc8e5c", "Leaving campus next month."),
    ("Yoga mat, 6 mm", "Yoga mats", FREE, 0, None, FAIR, None, "user3", "GEC 1", None, "1601925260368-ae2f83cf8b7f", "A few marks, still comfortable."),
    ("Running shoes, size 9", "Sports shoes", SELL, 1800, None, LIKE, "Nike", "user4", "ECC", 9, "1542291026-7eec264c27ff", "Worn three times, wrong size for me."),
    ("14 inch laptop for rent", "Laptops", RENT, 250, "day", GOOD, "Apple", "user5", "ECC", 2, "1496181133206-80ce9b88a853", "Charger included. Wiped before and after."),
    ("Wireless over-ear headphones", "Headphones", SELL, 900, None, GOOD, "boAt", "user6", "GEC 2", None, "1505740420928-5e560c06d30e", "Battery lasts about 20 hours."),
    ("Wireless mouse", "Mouse", SELL, 350, None, LIKE, "Logitech", "user1", "ECC", 4, "1527864550417-7fd91fc51a46", "With the USB receiver."),
    ("Slim keyboard", "Keyboards", LEND, 0, None, GOOD, "Apple", "user2", "ECC", 14, "1587829741301-dc798b83add3", "Lend for the training weeks."),
    ("Scientific calculator", "Calculators", SELL, 650, None, LIKE, "Casio", "user3", "GEC 1", None, "1587145820266-a5951ee6f620", "fx-991ES Plus. All keys work."),
    ("Bluetooth speaker", "Bluetooth speakers", RENT, 70, "day", GOOD, "JBL", "user4", "Recreational Center", None, "1608043152269-423dbba4e7e1", "Splash resistant."),
    ("24 inch monitor", "Monitors", SELL, 3800, None, GOOD, None, "user5", "ECC", 2, "1527443224154-c4a3942d3acf", "HDMI cable included."),
    ("Power bank, 10000 mAh", "Power banks", LEND, 0, None, GOOD, "Mi", "user6", "GEC 2", None, "1609091839311-d5365f9ff1c5", "For the long days."),
    ("Laptop backpack", "Backpacks", SELL, 700, None, LIKE, None, "user1", "ECC", 4, "1553062407-98eeb64c6a62", "Fits a 15 inch laptop."),
    ("Formal leather shoes, size 8", "Shoes", RENT, 100, "week", GOOD, "Bata", "user2", "ECC", 14, "1614252235316-8c857d38b5f4", "For assessment week."),
    ("Navy blazer, size M", "Formal wear", RENT, 150, "week", LIKE, None, "user4", "ECC", 9, "1507679799987-c73779587ccf", "Dry cleaned."),
    ("Grey hoodie, size L", "Hoodies", FREE, 0, None, GOOD, None, "user6", "GEC 2", None, "1556821840-3a63f95609a7", "Too big for me."),
    ("Smartwatch with two straps", "Smartwatches", SELL, 2200, None, GOOD, None, "user3", "GEC 1", None, "1523275335684-37898b6baf30", "Charger included."),
    ("Sunglasses", "Sunglasses", SELL, 400, None, LIKE, None, "user5", "ECC", 2, "1511499767150-a48a237f0083", "With the case."),
    ("Whey protein, 1 kg sealed", "Whey protein", SELL, 1900, None, NEW, None, "user2", "ECC", 14, "1593095948071-474c5cc2989d", "Sealed, expires late next year."),
    ("Chocolate box, sealed", "Chocolates", SELL, 120, None, NEW, None, "user1", "ECC", 4, "1549007994-cb92caebd54b", "Sealed and within date."),
    ("Chocolate chip cookies, 2 packs", "Biscuits", SELL, 60, None, NEW, None, "user3", "GEC 1", None, "1558961363-fa8fdf82db35", "Unopened packs."),
    ("Instant noodles, 4 packs", "Instant noodles", SELL, 80, None, NEW, "Maggi", "user4", "ECC", 9, "1612929633738-8fe44f7ec841", "Sealed packs, within date."),
    ("Chips, 3 sealed packets", "Packaged snacks", SELL, 50, None, NEW, None, "user5", "ECC", 2, "1566478989037-eec170784d0b", "Unopened."),
    ("Breakfast cereal, unopened box", "Breakfast cereals", SELL, 140, None, NEW, "Kellogg's", "user6", "GEC 2", None, "1521483451569-e33803c0330c", "Bought two, need one."),
    ("Energy bars, pack of 6", "Energy bars", SELL, 180, None, NEW, None, "user2", "ECC", 14, "1622484212850-eb596d769edc", "Sealed."),
    ("Cold coffee, 2 sealed bottles", "Drinks", SELL, 70, None, NEW, "Nescafe", "user2", "ECC", 14, "1461023058943-07fcbe16d735", "Sealed bottles."),
    ("Cola cans, pack of 2", "Drinks", SELL, 60, None, NEW, "Coca-Cola", "user4", "ECC", 9, "1622483767028-3f66f32aef97", "Unopened cans."),
    ("Orange juice, 1 litre", "Drinks", SELL, 90, None, NEW, "Real", "user5", "ECC", 2, "1600271886742-f049cd451bba", "Sealed, within date."),
    ("Toned milk carton", "Drinks", SELL, 45, None, NEW, "Nandini", "user1", "ECC", 4, "1563636619-e9143da7973b", "Unopened carton."),
    ("Butter popcorn, 2 packs", "Packaged snacks", SELL, 40, None, NEW, "Act II", "user6", "GEC 2", None, "1578849278619-e73505e9610f", "Sealed packs."),
    ("Dark chocolate bar, unopened", "Chocolates", SELL, 40, None, NEW, "Amul", "user3", "GEC 1", None, "1511381939415-e44015466834", "Unopened."),
    ("Choco cookies, sealed pack", "Biscuits", FREE, 0, None, NEW, "Unibic", "user2", "ECC", 14, "1499636136210-6f4ee915583e", "Extra pack, take it."),
]

# who, title, subcategory label, type, duration, budget, area, block, description
NEEDS = [
    ("user6", "Cricket bat for the weekend match", "Cricket bats", NeedType.BORROW, "2 days", 0, "GEC 2", None, "Will take good care of it."),
    ("user1", "Looking for a study chair", "Other items", NeedType.BUY, None, 800, "ECC", 4, "Any colour."),
    ("user3", "Laptop charger, type C", "Chargers", NeedType.RENT, "1 week", 100, "GEC 1", None, "Mine stopped working."),
    ("user5", "Late-night snacks before assessment", "Late-night snacks", NeedType.BUY, None, 100, "ECC", 2, "Anything packaged."),
    ("user4", "Badminton racket for evenings", "Badminton rackets", NeedType.BORROW, "1 week", 0, "ECC", 9, "Beginner here."),
]


def subcategory(db, label: str) -> str:
    slug = db.scalar(select(Category.slug).where(Category.label == label, Category.parent_id.is_not(None)))
    return slug or db.scalar(select(Category.slug).where(Category.label.like("Other%"), Category.parent_id.is_not(None)))


def seed() -> None:
    now = datetime.utcnow()
    with SessionLocal() as db:
        areas = {a.name: a for a in db.scalars(select(PickupArea))}
        place = lambda name, block: f"{name} - {block}" if block else name  # noqa: E731  (the API's own format)
        people = {}
        for number, (login, name, is_admin, role) in enumerate(PEOPLE, start=1):
            people[login] = User(
                name=name,
                email=f"{login}@example.com",
                password_hash=hash_password(PASSWORD),
                phone=f"90000000{number:02d}",
                role=role,
                is_admin=is_admin,
                is_active=True,
                joining_date=date.today() - timedelta(days=30 * number),
                email_verified_at=now,
            )
            db.add(people[login])
        db.flush()

        for i, (title, label, kind, price, unit, condition, brand, owner, area, block, photo, description) in enumerate(ITEMS):
            slug = subcategory(db, label)
            listing = Listing(
                owner_id=people[owner].id,
                title=title,
                brand=brand,
                category=categories.legacy_enum(slug),
                category_slug=slug,
                listing_type=kind,
                price=price,
                price_unit=unit,
                condition=condition,
                pickup_area_id=areas[area].id,
                block_no=block,
                location=place(area, block),
                description=description,
                status=ListingStatus.ACTIVE,
                # The last few are minutes old, so Night Cravings has a "Just added" shelf.
                created_at=now - (timedelta(minutes=5 + (len(ITEMS) - i) * 6) if i >= len(ITEMS) - 7 else timedelta(hours=1 + i * 7)),
                expires_at=now + timedelta(days=30),
            )
            db.add(listing)
            db.flush()
            db.add(ListingImage(
                listing_id=listing.id,
                cloudinary_public_id=f"local/{listing.id}",
                image_url=f"https://images.unsplash.com/photo-{photo}?w=900&h=675&fit=crop&q=70",
            ))

        for i, (who, title, label, kind, duration, budget, area, block, description) in enumerate(NEEDS):
            slug = subcategory(db, label)
            db.add(Need(
                user_id=people[who].id,
                title=title,
                category=categories.legacy_enum(slug),
                category_slug=slug,
                need_type=kind,
                duration=duration,
                budget=budget,
                location=place(area, block),
                description=description,
                status=NeedStatus.ACTIVE,
                created_at=now - timedelta(hours=3 + i * 9),
                expires_at=now + timedelta(days=14),
            ))
        db.commit()
    categories.invalidate()
    seed_conversations()


def seed_conversations() -> None:
    """Enquiries, chats, a closed deal and an offer, made through the real API so notifications and states match."""
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)  # not used as a context manager: no startup jobs

    def call(who, method, url, **kwargs):
        for limiter in vars(rate_limit).values():
            if hasattr(limiter, "_requests"):
                limiter._requests.clear()
        if who not in tokens:
            tokens[who] = client.post("/api/auth/login", json={"email": f"{who}@example.com", "password": PASSWORD}).json()["access_token"]
        response = client.request(method, url, headers={"Authorization": f"Bearer {tokens[who]}"}, **kwargs)
        assert response.status_code < 300, f"{method} {url} as {who}: {response.status_code} {response.text}"
        return response.json()

    tokens: dict = {}
    with SessionLocal() as db:
        listing = {l.title: l.id for l in db.scalars(select(Listing))}
        need = {n.title: n.id for n in db.scalars(select(Need))}

    def enquire(who, title, message):
        return call(who, "POST", f"/api/interests/listing/{listing[title]}", json={"message": message})["id"]

    def say(who, interest, body):
        call(who, "POST", f"/api/interests/{interest}/messages", json={"body": body})

    # Waiting for user1 to answer
    enquire("user2", "Yonex badminton racket with cover", "Is it free this weekend?")
    enquire("user3", "Wireless mouse", "Can I pick it up this evening?")

    # Accepted and chatting
    chat = enquire("user1", "Scientific calculator", "Still available?")
    call("user3", "PATCH", f"/api/interests/{chat}/accept")
    say("user3", chat, "Yes. I am at GEC 1 after 7.")
    say("user1", chat, "Great, see you at 7:30.")

    # A closed deal
    done = enquire("user1", "Hex dumbbells, 5 kg pair", "I would like these.")
    call("user2", "PATCH", f"/api/interests/{done}/accept")
    say("user2", done, "They are yours. Come by block 14.")
    call("user2", "POST", f"/api/interests/{done}/close-deal")

    # Declined
    no = enquire("user4", "Laptop backpack", "Would you take 400?")
    call("user1", "PATCH", f"/api/interests/{no}/reject", json={"reply": "Price is not negotiable"})

    # An offer on a request, waiting for user4
    call("user1", "POST", f"/api/needs/{need['Badminton racket for evenings']}/offers", json={"listing_id": listing["Yonex badminton racket with cover"], "message": "You can borrow mine."})


def main() -> None:
    apply_migrations()
    if not inspect(engine).has_table("users"):
        sys.exit("The migrations did not run. See the log above.")
    with SessionLocal() as db:
        empty = db.scalar(select(User.id).limit(1)) is None
    if empty:
        seed()
        print(f"\nSeeded {len(PEOPLE)} accounts, {len(ITEMS)} listings and {len(NEEDS)} requests.")

    print("\nLog in with any of these (password: %s)" % PASSWORD)
    for login, name, is_admin, _ in PEOPLE:
        print(f"  {login}@example.com   {name}{'   (admin)' if is_admin else ''}")
    print("\nAPI on http://127.0.0.1:8000. Run `npm run dev` for the site. Ctrl+C to stop.\n")

    if "--seed-only" in sys.argv:
        return

    import uvicorn

    from app.main import app

    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
