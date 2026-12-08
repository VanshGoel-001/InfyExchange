"""API tests: the real total on GET /listings and the facet counts on GET /listings/facets.

The redesigned Browse screen shows "34 listings", pages with "Load more", and disables filter values that
would give no results. All three need numbers from the server rather than from the page it happens to hold.
"""

from app.utils.enums import ItemCondition, ListingCategory, ListingStatus, ListingType
from tests.conftest import make_user
from tests.support import add_listing

LISTINGS = "/api/listings"
FACETS = "/api/listings/facets"


def _seed(db):
    owner = make_user(db)
    add_listing(db, owner, title="cheap racket", category=ListingCategory.BADMINTON, price=300, condition=ItemCondition.GOOD)
    add_listing(db, owner, title="pricey racket", category=ListingCategory.BADMINTON, price=3000, condition=ItemCondition.NEW)
    add_listing(db, owner, title="rented bat", category=ListingCategory.CRICKET, listing_type=ListingType.RENT, price=100, price_unit="day")
    add_listing(db, owner, title="free book", category=ListingCategory.OTHER, listing_type=ListingType.GIVEAWAY, price=0)
    add_listing(db, owner, title="sold racket", category=ListingCategory.BADMINTON, status=ListingStatus.SOLD)
    return owner


class TestTotalCount:
    def test_total_header_is_the_full_match_count_not_the_page_size(self, client, db_session):
        """TC-API-FCT-001 | AC-05.3 | T08 | business | X-Total-Count counts every match; limit and skip only shape the page"""
        _seed(db_session)
        response = client.get(LISTINGS, params={"limit": 2})
        assert len(response.json()) == 2
        assert response.headers["X-Total-Count"] == "4"
        later = client.get(LISTINGS, params={"limit": 2, "skip": 3})
        assert len(later.json()) == 1
        assert later.headers["X-Total-Count"] == "4"

    def test_total_follows_the_filters_and_search(self, client, db_session):
        """TC-API-FCT-002 | AC-05.2 | T08 | business | the total respects type, price and search, and is 0 when nothing matches"""
        _seed(db_session)
        assert client.get(LISTINGS, params={"listing_type": "RENT"}).headers["X-Total-Count"] == "1"
        assert client.get(LISTINGS, params={"min_price": 200, "max_price": 500}).headers["X-Total-Count"] == "1"
        assert client.get(LISTINGS, params={"search": "racket"}).headers["X-Total-Count"] == "2"
        assert client.get(LISTINGS, params={"search": "zzzz"}).headers["X-Total-Count"] == "0"

    def test_total_header_is_readable_from_the_browser(self, client, db_session):
        """TC-API-FCT-003 | AC-05.3 | T08 | business | CORS exposes X-Total-Count so the SPA can read it"""
        _seed(db_session)
        response = client.get(LISTINGS, headers={"Origin": "http://localhost:5173"})
        assert "x-total-count" in response.headers.get("access-control-expose-headers", "").lower()


class TestFacets:
    def test_counts_by_type_category_condition_and_area(self, client, db_session):
        """TC-API-FCT-010 | AC-05.2 | T08 | positive | each facet value carries how many active listings it would give"""
        _seed(db_session)
        body = client.get(FACETS).json()
        assert body["total"] == 4
        assert body["listing_types"] == {"SELL": 2, "RENT": 1, "GIVEAWAY": 1}
        assert body["categories"]["badminton-rackets"] == 2
        assert body["conditions"] == {"GOOD": 3, "NEW": 1}
        assert body["pickup_areas"] == {}

    def test_a_facet_ignores_its_own_filter_but_obeys_the_others(self, client, db_session):
        """TC-API-FCT-011 | AC-05.2 | T08 | business | picking RENT keeps SELL counted in the type facet, while the category facet narrows"""
        _seed(db_session)
        body = client.get(FACETS, params={"listing_type": "RENT"}).json()
        assert body["listing_types"] == {"SELL": 2, "RENT": 1, "GIVEAWAY": 1}
        assert body["conditions"] == {"GOOD": 1}
        assert list(body["categories"].values()) == [1]
        assert body["total"] == 1

    def test_sold_listings_are_never_counted(self, client, db_session):
        """TC-API-FCT-012 | AC-05.1 | T08 | business | only ACTIVE listings are counted, as in the list itself"""
        _seed(db_session)
        assert client.get(FACETS, params={"category": "badminton-rackets"}).json()["total"] == 2

    def test_price_histogram_covers_paid_listings_in_16_buckets(self, client, db_session):
        """TC-API-FCT-013 | AC-05.2 | T08 | business | 16 buckets of 250 rupees for sale and rent; the last also holds everything above"""
        _seed(db_session)
        buckets = client.get(FACETS).json()["price_histogram"]
        assert len(buckets) == 16
        assert buckets[0] == 1  # 100 (rent)
        assert buckets[1] == 1  # 300
        assert buckets[12] == 1  # 3000 / 250
        assert sum(buckets) == 3

    def test_price_histogram_ignores_the_price_filter(self, client, db_session):
        """TC-API-FCT-014 | AC-05.2 | T08 | business | the histogram shows where prices sit, so it does not shrink when a price range is chosen"""
        _seed(db_session)
        wide = client.get(FACETS).json()["price_histogram"]
        narrow = client.get(FACETS, params={"min_price": 200, "max_price": 400}).json()["price_histogram"]
        assert wide == narrow

    def test_search_narrows_the_counts(self, client, db_session):
        """TC-API-FCT-015 | AC-05.2 | T08 | business | typed words apply to every facet"""
        _seed(db_session)
        body = client.get(FACETS, params={"search": "racket"}).json()
        assert body["total"] == 2
        assert body["listing_types"] == {"SELL": 2}

    def test_invalid_filter_is_rejected(self, client):
        """TC-API-FCT-016 | AC-05.3 | T08 | negative | a bad enum value is a 422, same as the list"""
        assert client.get(FACETS, params={"listing_type": "NOPE"}).status_code == 422

    def test_facets_route_is_not_mistaken_for_a_listing_id(self, client, db_session):
        """TC-API-FCT-017 | AC-05.4 | T08 | negative | /facets is its own route, not GET /listings/{id}"""
        assert client.get(FACETS).status_code == 200


class TestOwnerCardFields:
    def test_detail_says_whether_the_owner_is_verified_and_when_they_joined(self, client, db_session):
        """TC-API-FCT-020 | AC-05.4 | T08 | business | the detail answer carries owner_verified and owner_joined, and no contact details"""
        owner = make_user(db_session)
        listing = add_listing(db_session, owner)
        body = client.get(f"{LISTINGS}/{listing.id}").json()
        assert body["owner_verified"] is (owner.email_verified_at is not None)
        assert body["owner_joined"].startswith(owner.created_at.date().isoformat())
        assert owner.email not in str(body)

    def test_the_list_does_not_carry_the_owner_card_fields(self, client, db_session):
        """TC-API-FCT-021 | AC-05.4 | T08 | business | only the detail answer has them"""
        add_listing(db_session, make_user(db_session))
        card = client.get(LISTINGS).json()[0]
        assert "owner_joined" not in card and "owner_verified" not in card
