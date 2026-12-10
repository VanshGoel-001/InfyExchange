"""Edge inputs found by the production audit (2026-12-09): ids past PostgreSQL's integer range, a block placed
before an enquiry is accepted, invisible characters, phone separators, non-ASCII digits, future joining dates and
Indian name formats. The client rules in src/utils/validate.js mirror these (scripts/checks/validate.check.mjs).
"""

import pytest

from app.utils.enums import InterestStatus
from tests.conftest import auth_headers, make_interest, make_listing, make_user, register_payload
from tests.support import add_need, listing_form, need_payload

PAST_INT32 = 2_147_483_648  # PostgreSQL integer columns stop at 2_147_483_647
PAST_INT64 = 9_223_372_036_854_775_808


@pytest.fixture()
def member(db_session):
    return make_user(db_session)


@pytest.fixture()
def admin(db_session):
    return make_user(db_session, is_admin=True)


class TestIdsOutsideTheDatabaseRange:
    @pytest.mark.parametrize("big", [PAST_INT32, PAST_INT64, 0])
    @pytest.mark.parametrize(
        "method,path",
        [
            ("GET", "/api/listings/{id}"),
            ("GET", "/api/needs/{id}"),
            ("GET", "/api/interests/{id}/chat"),
            ("GET", "/api/interests/{id}/contact"),
            ("POST", "/api/notifications/{id}/read"),
            ("PATCH", "/api/offers/{id}/accept"),
        ],
    )
    def test_member_paths_answer_422(self, client, member, method, path, big):
        """TC-API-EDG-001 | - | - | negative | an id past the database's integer range (or 0) in a path is a 422, never a 500"""
        response = client.request(method, path.format(id=big), headers=auth_headers(member))

        assert response.status_code == 422

    @pytest.mark.parametrize("big", [PAST_INT32, PAST_INT64])
    @pytest.mark.parametrize(
        "method,path,body",
        [
            ("PATCH", "/api/admin/users/{id}", {"is_active": False}),
            ("DELETE", "/api/admin/listings/{id}", {"reason": "Breaks the rules"}),
            ("PATCH", "/api/admin/categories/{id}", {"label": "Renamed"}),
        ],
    )
    def test_admin_paths_answer_422(self, client, admin, method, path, body, big):
        """TC-API-EDG-002 | - | - | negative | admin routes bound their ids the same way"""
        response = client.request(method, path.format(id=big), headers=auth_headers(admin), json=body)

        assert response.status_code == 422

    @pytest.mark.parametrize("big", [PAST_INT32, PAST_INT64])
    def test_ids_in_bodies_and_queries_answer_422(self, client, db_session, member, admin, big):
        """TC-API-EDG-003 | - | - | negative | pickup_area_id, an offer's listing_id, a merge target and query ids are bounded too"""
        need = add_need(db_session, admin)
        listing = make_listing(db_session, member)
        interest = make_interest(db_session, listing, admin, InterestStatus.ACCEPTED)

        checks = [
            client.post("/api/listings", headers=auth_headers(member), data=listing_form(pickup_area_id=big)),
            client.post(f"/api/needs/{need.id}/offers", headers=auth_headers(member), json={"listing_id": big}),
            client.post("/api/admin/categories/1/merge", headers=auth_headers(admin), json={"into_id": big}),
            client.get(f"/api/listings?pickup_area_id={big}"),
            client.get(f"/api/listings?min_price={big}"),
            client.get(f"/api/interests/{interest.id}/chat?after_id={big}", headers=auth_headers(member)),
        ]

        assert [r.status_code for r in checks] == [422] * len(checks)


class TestBlockBeforeAccept:
    def test_owner_cannot_accept_after_the_enquirer_blocked_them(self, client, db_session, member):
        """TC-API-EDG-010 | - | - | security | a block either way refuses accept, which would otherwise open the chat and contact details"""
        buyer = make_user(db_session)
        listing = make_listing(db_session, member)
        interest = make_interest(db_session, listing, buyer, InterestStatus.PENDING)

        assert client.post(f"/api/interests/{interest.id}/block", headers=auth_headers(buyer)).status_code == 200
        response = client.patch(f"/api/interests/{interest.id}/accept", headers=auth_headers(member))

        assert response.status_code == 403
        assert "block" not in response.json()["detail"].lower()  # never says who blocked whom
        db_session.refresh(interest)
        assert interest.status == InterestStatus.PENDING

    def test_owner_cannot_accept_after_blocking_the_enquirer(self, client, db_session, member):
        """TC-API-EDG-011 | - | - | security | the owner's own block refuses accept too, until it is lifted"""
        buyer = make_user(db_session)
        listing = make_listing(db_session, member)
        interest = make_interest(db_session, listing, buyer, InterestStatus.PENDING)

        client.post(f"/api/interests/{interest.id}/block", headers=auth_headers(member))
        assert client.patch(f"/api/interests/{interest.id}/accept", headers=auth_headers(member)).status_code == 403

        client.delete(f"/api/interests/{interest.id}/block", headers=auth_headers(member))
        assert client.patch(f"/api/interests/{interest.id}/accept", headers=auth_headers(member)).status_code == 200


INVISIBLE = "​‌‍⁠﻿"


class TestInvisibleCharactersAreBlank:
    def test_listing_title_and_description(self, client, member):
        """TC-API-EDG-020 | - | - | negative | a title or description made only of zero-width/format characters is blank"""
        for field in ("title", "description"):
            response = client.post("/api/listings", headers=auth_headers(member), data=listing_form(**{field: INVISIBLE}))
            assert response.status_code == 422, field

    def test_listing_title_counts_only_visible_characters(self, client, member):
        """TC-API-EDG-021 | - | - | negative | "A" padded with zero-width spaces is still one character"""
        response = client.post("/api/listings", headers=auth_headers(member), data=listing_form(title="​A​​"))

        assert response.status_code == 422

    def test_need_fields(self, client, member):
        """TC-API-EDG-022 | - | - | negative | need title, location and description treat format characters as blank"""
        for field in ("title", "location", "description"):
            response = client.post("/api/needs", headers=auth_headers(member), json=need_payload(**{field: INVISIBLE}))
            assert response.status_code == 422, field

    def test_chat_message_and_report_reason(self, client, db_session, member):
        """TC-API-EDG-023 | - | - | negative | an invisible chat message is empty; a report reason needs five visible characters"""
        buyer = make_user(db_session)
        interest = make_interest(db_session, make_listing(db_session, member), buyer, InterestStatus.ACCEPTED)

        message = client.post(f"/api/interests/{interest.id}/messages", headers=auth_headers(buyer), json={"body": INVISIBLE})
        report = client.post(f"/api/interests/{interest.id}/report", headers=auth_headers(buyer), json={"reason": "ab" + INVISIBLE + "c"})

        assert message.status_code == 422
        assert report.status_code == 422

    def test_zero_width_joiner_inside_a_word_is_kept(self, client, member):
        """TC-API-EDG-024 | - | - | positive | ZWJ/ZWNJ inside Indic words are legitimate and stored as typed"""
        title = "ಕನ್‌ನಡ ಪುಸ್ತಕ"
        response = client.post("/api/listings", headers=auth_headers(member), data=listing_form(title=title))

        assert response.status_code == 201
        assert response.json()["title"] == title


class TestPhoneRule:
    @pytest.mark.parametrize(
        "typed",
        ["﻿9876543210", "98765 43210", "98765\t43210", "98765\u008543210", "98765‐43210", " 9876543210"],
    )
    def test_only_ascii_spaces_hyphens_and_plus91_are_stripped(self, client, member, typed):
        """TC-API-EDG-030 | - | - | negative | BOM, NBSP, tab, NEL and Unicode hyphens are refused, as the client does"""
        response = client.patch("/api/users/me/phone", headers=auth_headers(member), json={"phone": typed})

        assert response.status_code == 422

    @pytest.mark.parametrize("typed", ["+91 98765-43210", " 9876543210 ", "98765 43210", "+919876543210"])
    def test_allowed_forms_are_normalized(self, client, member, typed):
        """TC-API-EDG-031 | - | - | positive | spaces, hyphens and a leading +91 are removed"""
        response = client.patch("/api/users/me/phone", headers=auth_headers(member), json={"phone": typed})

        assert response.status_code == 200
        assert response.json()["phone"] == "9876543210"


class TestWholeRupeesInAsciiDigits:
    @pytest.mark.parametrize("price", ["500.00", "५००", "500.5", "1e3", "+500", "5 00"])
    def test_listing_price_form(self, client, member, price):
        """TC-API-EDG-040 | - | - | negative | a price is ASCII digits only, like the form requires"""
        response = client.post("/api/listings", headers=auth_headers(member), data=listing_form(price=price))

        assert response.status_code == 422

    @pytest.mark.parametrize("price", [" 500", "500 ", "\t500 "])
    def test_listing_price_surrounding_spaces_are_trimmed(self, client, member, price):
        """TC-API-EDG-043 | - | - | positive | spaces around a price are trimmed, as the form trims them (String.trim)"""
        response = client.post("/api/listings", headers=auth_headers(member), data=listing_form(price=price))

        assert response.status_code == 201
        assert response.json()["price"] == 500

    @pytest.mark.parametrize("budget", ["५००", "500.00", 500.0, 500.5, True])
    def test_need_budget_json(self, client, member, budget):
        """TC-API-EDG-041 | - | - | negative | a budget is a whole number: no decimals, booleans or non-ASCII digits"""
        response = client.post("/api/needs", headers=auth_headers(member), json=need_payload(budget=budget))

        assert response.status_code == 422

    def test_price_edit_json(self, client, db_session, member):
        """TC-API-EDG-042 | - | - | negative | editing the price follows the same rule"""
        listing = make_listing(db_session, member)

        assert client.put(f"/api/listings/{listing.id}", headers=auth_headers(member), json={"price": "५००"}).status_code == 422
        assert client.put(f"/api/listings/{listing.id}", headers=auth_headers(member), json={"price": 250}).status_code == 200


class TestJoiningDateAndNames:
    def test_future_joining_date_refused_at_registration(self, client):
        """TC-API-EDG-050 | - | - | negative | registration refuses a joining date in the future, like the profile forms"""
        body = register_payload("future.joiner@gmail.com") | {"joining_date": "2099-01-01"}

        assert client.post("/api/auth/register", json=body).status_code == 422

    @pytest.mark.parametrize("name", ["K.Ramesh", "S.R.Krishnan", "क्‍ष राम", "ಕನ್‌ನಡ ರಾವ್", "D'Souza", "Anne-Marie"])
    def test_indian_name_formats_accepted(self, client, name):
        """TC-API-EDG-051 | - | - | positive | initials without spaces and ZWJ/ZWNJ inside Indic names are valid names"""
        body = register_payload(f"name.{abs(hash(name))}@gmail.com") | {"name": name}

        assert client.post("/api/auth/register", json=body).status_code == 201

    @pytest.mark.parametrize("name", ["K.Ramesh1", "Ram <b>", "‍Ram", "Ram‌", "visit x.com", "www Ram", "Ram@home", "Ram evil.ru", "promo.shop", "Ram bit.do", "t.me"])
    def test_still_refused(self, client, name):
        """TC-API-EDG-052 | - | - | negative | digits, symbols, links and joiners that are not between letters are refused"""
        body = register_payload(f"bad.{abs(hash(name))}@gmail.com") | {"name": name}

        assert client.post("/api/auth/register", json=body).status_code == 422
