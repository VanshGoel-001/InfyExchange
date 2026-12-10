"""Admin-pinned listings for the Home page hero: at most two, active with a photo, and every change in the Admin log."""

import pytest
from sqlalchemy import select

from app.models.audit_log import AuditLog
from app.utils.enums import ListingStatus
from tests.conftest import auth_headers, make_user
from tests.support import add_image, add_listing


@pytest.fixture()
def admin(db_session):
    return make_user(db_session, is_admin=True)


@pytest.fixture()
def owner(db_session):
    return make_user(db_session)


def photo_listing(db, owner, **overrides):
    listing = add_listing(db, owner, **overrides)
    add_image(db, listing)
    return listing


def pin(client, admin, listing_id, replace=None):
    body = {"replace_listing_id": replace} if replace is not None else {}
    return client.post(f"/api/admin/listings/{listing_id}/pin", headers=auth_headers(admin), json=body)


def pinned_ids(client):
    return [item["id"] for item in client.get("/api/listings/pinned").json()]


class TestHeroPins:
    def test_nothing_pinned_answers_an_empty_list(self, client):
        """TC-API-PIN-001 | - | - | positive | with no pins the public list is empty, so the page fills the hero with its fallback"""
        response = client.get("/api/listings/pinned")

        assert response.status_code == 200
        assert response.json() == []

    def test_admin_pins_and_the_public_list_shows_it_in_pin_order(self, client, db_session, admin, owner):
        """TC-API-PIN-002 | - | - | positive | pinned listings come back first-pinned first, in the same shape as GET /listings"""
        first, second = photo_listing(db_session, owner), photo_listing(db_session, owner)

        assert pin(client, admin, first.id).status_code == 200
        assert pin(client, admin, second.id).status_code == 200

        items = client.get("/api/listings/pinned").json()
        assert [item["id"] for item in items] == [first.id, second.id]
        assert {"title", "price", "image_url", "listing_type"} <= set(items[0])

    def test_pin_and_unpin_are_in_the_admin_log(self, client, db_session, admin, owner):
        """TC-API-PIN-003 | - | - | positive | pinning and unpinning each write an Admin log entry"""
        listing = photo_listing(db_session, owner)

        pin(client, admin, listing.id)
        assert client.delete(f"/api/admin/listings/{listing.id}/pin", headers=auth_headers(admin)).status_code == 200

        actions = db_session.scalars(select(AuditLog.action).where(AuditLog.target_id == str(listing.id))).all()
        assert actions == ["PIN_LISTING_HERO", "UNPIN_LISTING_HERO"]
        assert pinned_ids(client) == []

    def test_a_listing_without_a_photo_cannot_be_pinned(self, client, db_session, admin, owner):
        """TC-API-PIN-004 | - | - | negative | the hero shows photo cards, so a listing without a photo is refused"""
        listing = add_listing(db_session, owner)

        response = pin(client, admin, listing.id)

        assert response.status_code == 400
        assert pinned_ids(client) == []

    @pytest.mark.parametrize("status", [ListingStatus.SOLD, ListingStatus.RENTED, ListingStatus.UNAVAILABLE])
    def test_a_listing_that_is_not_active_cannot_be_pinned(self, client, db_session, admin, owner, status):
        """TC-API-PIN-005 | - | - | negative | only active listings can be pinned"""
        listing = photo_listing(db_session, owner, status=status)

        assert pin(client, admin, listing.id).status_code == 400

    def test_a_third_pin_asks_which_one_to_replace(self, client, db_session, admin, owner):
        """TC-API-PIN-006 | - | - | negative | with two pinned, a third is refused (409) until the admin names one to replace"""
        a, b, c = (photo_listing(db_session, owner) for _ in range(3))
        pin(client, admin, a.id)
        pin(client, admin, b.id)

        response = pin(client, admin, c.id)

        assert response.status_code == 409
        assert pinned_ids(client) == [a.id, b.id]

    def test_naming_a_pin_to_replace_swaps_it(self, client, db_session, admin, owner):
        """TC-API-PIN-007 | - | - | positive | the chosen pin is removed and the new one added, both logged"""
        a, b, c = (photo_listing(db_session, owner) for _ in range(3))
        pin(client, admin, a.id)
        pin(client, admin, b.id)

        response = pin(client, admin, c.id, replace=a.id)

        assert response.status_code == 200
        assert pinned_ids(client) == [b.id, c.id]
        unpinned = db_session.scalar(select(AuditLog).where(AuditLog.action == "UNPIN_LISTING_HERO", AuditLog.target_id == str(a.id)))
        assert unpinned is not None

    def test_replacing_a_listing_that_is_not_pinned_is_refused(self, client, db_session, admin, owner):
        """TC-API-PIN-008 | - | - | negative | replace_listing_id must name one of the current pins"""
        a, b, c, d = (photo_listing(db_session, owner) for _ in range(4))
        pin(client, admin, a.id)
        pin(client, admin, b.id)

        assert pin(client, admin, c.id, replace=d.id).status_code == 400
        assert pinned_ids(client) == [a.id, b.id]

    def test_a_pinned_listing_that_stops_being_active_leaves_the_hero_and_frees_its_slot(self, client, db_session, admin, owner):
        """TC-API-PIN-009 | - | - | positive | a sold pin is no longer shown and no longer counts toward the two slots"""
        a, b, c = (photo_listing(db_session, owner) for _ in range(3))
        pin(client, admin, a.id)
        pin(client, admin, b.id)
        a.status = ListingStatus.SOLD
        db_session.commit()

        assert pinned_ids(client) == [b.id]
        assert pin(client, admin, c.id).status_code == 200
        assert pinned_ids(client) == [b.id, c.id]

    def test_pinning_again_changes_nothing(self, client, db_session, admin, owner):
        """TC-API-PIN-010 | - | - | positive | pinning a listing that is already pinned is accepted and keeps its place"""
        a, b = photo_listing(db_session, owner), photo_listing(db_session, owner)
        pin(client, admin, a.id)
        pin(client, admin, b.id)

        assert pin(client, admin, a.id).status_code == 200
        assert pinned_ids(client) == [a.id, b.id]

    def test_members_cannot_pin(self, client, db_session, owner):
        """TC-API-PIN-011 | - | - | negative | pinning is an admin action"""
        listing = photo_listing(db_session, owner)

        assert pin(client, owner, listing.id).status_code == 403
        assert client.delete(f"/api/admin/listings/{listing.id}/pin", headers=auth_headers(owner)).status_code == 403

    def test_admin_listing_rows_say_which_are_pinned(self, client, db_session, admin, owner):
        """TC-API-PIN-012 | - | - | positive | the Admin listings table carries hero_pinned for its Pin / Unpin button"""
        pinned, other = photo_listing(db_session, owner), photo_listing(db_session, owner)
        pin(client, admin, pinned.id)

        rows = {row["id"]: row for row in client.get("/api/admin/listings", headers=auth_headers(admin)).json()["items"]}

        assert rows[pinned.id]["hero_pinned"] is True
        assert rows[other.id]["hero_pinned"] is False
