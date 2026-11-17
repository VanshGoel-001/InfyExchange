"""Shared builders for the spec-derived test suite.

Plain helpers only: no fixtures and no import-time side effects. Fixtures that
already exist live in ``tests/conftest.py`` (``client``, ``db_session``,
``make_user``, ``auth_headers``, ``make_listing``, ``make_interest``,
``register_payload``) and are reused as-is.

Docstring convention used by every new test (parsed to build test.md tables)::

    TC-<LAYER>-<AREA>-<NNN> | AC-xx.y[, AC-..] | Tnn[, Tnn] | <kind> | <description>

where <kind> is one of: positive, negative, boundary, business.
"""

import itertools
import json
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.models import Interest, Listing, ListingImage, Need
from app.utils.category_seed import LEGACY_TO_SLUG
from app.utils.enums import (
    InterestStatus,
    ItemCondition,
    ListingCategory,
    ListingStatus,
    ListingType,
    NeedStatus,
    NeedType,
)

# Smallest byte strings that pass the magic-byte checks in services/cloudinary.py
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 32
WEBP_BYTES = b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"\x00" * 16

_counter = itertools.count(1)


def admin_delete(client, url: str, headers: dict, reason: str = "Breaks the rules"):
    """An admin removal now has to carry a reason (httpx's delete() cannot send a body)."""
    return client.request("DELETE", url, headers=headers, json={"reason": reason})


def image_part(name: str = "photo.png", content: bytes = PNG_BYTES, content_type: str = "image/png"):
    """One ``images`` multipart part for ``client.post(..., files=[...])``."""
    return ("images", (name, content, content_type))


def listing_form(**overrides) -> dict:
    """Valid multipart form fields for POST /api/listings.

    Pass ``field=None`` to omit a field entirely.
    """
    form = {
        "title": "Yonex racket",
        "category": "BADMINTON",
        "listing_type": "SELL",
        "price": "500",
        "condition": "GOOD",
        "pickup_area_id": "1",  # ECC, seeded by conftest like the migration does
        "description": "Lightly used racket",
    }
    for key, value in overrides.items():
        if value is None:
            form.pop(key, None)
        else:
            form[key] = str(value)
    return form


def need_payload(**overrides) -> dict:
    """Valid JSON body for POST /api/needs."""
    body = {
        "title": "Need a squash racket",
        "category": "SQUASH",
        "need_type": "BORROW",
        "duration": "1 week",
        "budget": 0,
        "location": "ECC",
        "description": "Looking to borrow a racket for a week",
    }
    body.update(overrides)
    return body


def add_listing(db, owner, **overrides) -> Listing:
    now = datetime.utcnow()
    fields = dict(
        owner_id=owner.id,
        title=f"Listing {next(_counter)}",
        category=ListingCategory.BADMINTON,
        listing_type=ListingType.SELL,
        price=100,
        price_unit=None,
        condition=ItemCondition.GOOD,
        location="ECC",
        description="Test description",
        status=ListingStatus.ACTIVE,
        created_at=now,
        expires_at=now + timedelta(days=7),
    )
    fields.update(overrides)
    # Rows a person posts today carry the new category slug; tests that want a row written by the previous
    # release (old enum value only) pass category_slug=None.
    if "category_slug" not in fields:
        fields["category_slug"] = LEGACY_TO_SLUG[getattr(fields["category"], "value", fields["category"])]
    listing = Listing(**fields)
    db.add(listing)
    db.commit()
    db.refresh(listing)
    return listing


def add_image(db, listing, public_id: str | None = None, url: str | None = None) -> ListingImage:
    n = next(_counter)
    image = ListingImage(
        listing_id=listing.id,
        cloudinary_public_id=public_id or f"test/img-{n}",
        image_url=url or f"https://res.cloudinary.com/test/img-{n}.png",
    )
    db.add(image)
    db.commit()
    db.refresh(image)
    return image


def add_need(db, user, **overrides) -> Need:
    now = datetime.utcnow()
    fields = dict(
        user_id=user.id,
        title=f"Need {next(_counter)}",
        category=ListingCategory.SQUASH,
        need_type=NeedType.BORROW,
        duration=None,
        budget=0,
        location="ECC",
        description="Test need description",
        status=NeedStatus.ACTIVE,
        created_at=now,
        expires_at=now + timedelta(days=7),
    )
    fields.update(overrides)
    if "category_slug" not in fields:
        fields["category_slug"] = LEGACY_TO_SLUG[getattr(fields["category"], "value", fields["category"])]
    need = Need(**fields)
    db.add(need)
    db.commit()
    db.refresh(need)
    return need


def add_interest(db, listing, user, status: InterestStatus = InterestStatus.PENDING, message: str | None = "hi") -> Interest:
    interest = Interest(
        listing_id=listing.id,
        interested_user_id=user.id,
        message=message,
        status=status,
    )
    db.add(interest)
    db.commit()
    db.refresh(interest)
    return interest


class FakeCloudinary:
    """Records calls instead of talking to Cloudinary.

    ``fail_on`` holds 1-based upload call numbers that fail like a Cloudinary outage
    (RuntimeError); ``invalid_on`` holds ones rejected by our own checks (ValueError, whose
    message reaches the user); ``delete_raises`` makes every delete raise.
    """

    def __init__(self, fail_on=(), delete_raises=False, invalid_on=()):
        self.fail_on = set(fail_on)
        self.invalid_on = set(invalid_on)
        self.delete_raises = delete_raises
        self.upload_calls = 0
        self.deleted: list[str] = []

    async def upload(self, file, listing_id):
        self.upload_calls += 1
        n = self.upload_calls
        if n in self.fail_on:
            raise RuntimeError("simulated upload failure")
        if n in self.invalid_on:
            raise ValueError("Image is too small. Use a photo at least 600 pixels wide.")
        return {
            "public_id": f"test/{listing_id}/{n}",
            "url": f"https://res.cloudinary.com/test/{listing_id}/{n}.png",
        }

    def delete(self, public_id):
        if self.delete_raises:
            raise RuntimeError("simulated Cloudinary outage")
        self.deleted.append(public_id)


def install_fake_cloudinary(monkeypatch, fail_on=(), delete_raises=False, invalid_on=()) -> FakeCloudinary:
    """Patch the Cloudinary functions as imported by the listings router."""
    fake = FakeCloudinary(fail_on, delete_raises, invalid_on)
    monkeypatch.setattr("app.routers.listings.upload_image", fake.upload)
    monkeypatch.setattr("app.routers.listings.delete_image", fake.delete)
    return fake


class LocalBrevoServer:
    """A real HTTP server on 127.0.0.1 standing in for Brevo's API.

    The application really POSTs to it over a socket. Each request is kept in
    ``requests`` as ``{"path", "headers", "json"}`` and answered with ``status``
    and ``reply``. It checks what *we* send; it says nothing about how the real
    Brevo behaves, which needs a live API key to test.
    """

    def __init__(self):
        self.requests: list[dict] = []
        self.status = 201
        self.reply: dict = {"messageId": "<test@infyexchange>"}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                outer.requests.append(
                    {
                        "path": self.path,
                        "headers": {k.lower(): v for k, v in self.headers.items()},
                        "json": json.loads(body),
                    }
                )
                payload = json.dumps(outer.reply).encode()
                self.send_response(outer.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}/v3/smtp/email"

    def start(self):
        self._thread.start()

    def stop(self):
        self._server.shutdown()
        self._server.server_close()
