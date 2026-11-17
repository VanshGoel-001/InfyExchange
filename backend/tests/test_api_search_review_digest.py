"""API and service tests: listing search, listings that never expire with an admin review list,
the member emails, and the daily digest with its unsubscribe link.
"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.config import settings
from app.models import User
from app.services import digest
from app.utils.enums import InterestStatus, ListingCategory, ListingStatus
from app.utils.search import escape_like, search_words
from tests.conftest import auth_headers, make_user
from tests.support import add_interest, add_listing, install_fake_cloudinary, listing_form

LISTINGS = "/api/listings"
INTERESTS = "/api/interests"
ADMIN_LISTINGS = "/api/admin/listings"
UNSUBSCRIBE = "/api/email/unsubscribe"


def _titles(client, **params):
    return sorted(item["title"] for item in client.get(LISTINGS, params=params).json())


@pytest.fixture
def catalogue(db_session):
    owner = make_user(db_session)
    add_listing(db_session, owner, title="Yonex Astrox racket", description="Light and fast", category=ListingCategory.BADMINTON)
    add_listing(db_session, owner, title="Feather pack", description="Twelve in a tube", category=ListingCategory.BADMINTON, category_slug="shuttlecocks")
    add_listing(db_session, owner, title="Stiga set", description="Two bats and three balls", category=ListingCategory.TABLE_TENNIS, brand="Stiga")
    add_listing(db_session, owner, title="Match ball", description="Size 5, barely used", category=ListingCategory.FOOTBALL, brand="Nivia", location="GEC 2")
    add_listing(db_session, owner, title="100% wool_jersey", description="Team kit", category=ListingCategory.OTHER)
    return owner


class TestSearch:
    def test_partial_words_and_any_case(self, client, catalogue):
        """TC-API-SRC-001 | AC-05.2 | T08 | positive | part of a word matches, in any letter case"""
        assert _titles(client, search="astr") == ["Yonex Astrox racket"]
        assert _titles(client, search="YONEX") == ["Yonex Astrox racket"]

    def test_every_word_must_match(self, client, catalogue):
        """TC-API-SRC-002 | AC-05.2 | T08 | business | several words narrow the result: each one has to match somewhere"""
        assert _titles(client, search="yonex racket") == ["Yonex Astrox racket"]
        assert _titles(client, search="yonex ball") == []

    def test_description_brand_and_location_are_searched(self, client, catalogue):
        """TC-API-SRC-003 | AC-05.2 | T08 | positive | a word can match the description, the brand or the pickup place, not only the title"""
        assert _titles(client, search="barely") == ["Match ball"]
        assert _titles(client, search="nivia") == ["Match ball"]
        assert _titles(client, search="gec") == ["Match ball"]

    @pytest.mark.parametrize("word, expected", [
        ("tt", ["Stiga set"]),
        ("ping pong", ["Stiga set"]),
        ("soccer", ["Match ball"]),
        ("shuttle", ["Feather pack"]),
        ("badminton", ["Feather pack", "Yonex Astrox racket"]),
    ])
    def test_everyday_words_find_the_category(self, client, catalogue, word, expected):
        """TC-API-SRC-004 | AC-05.2 | T08 | business | common words and short forms find the category they mean"""
        assert _titles(client, search=word) == expected

    def test_wildcards_are_ordinary_characters(self, client, catalogue):
        """TC-API-SRC-005 | AC-18.1 | T16 | negative | % and _ typed by a person match only themselves"""
        assert _titles(client, search="%") == ["100% wool_jersey"]
        assert _titles(client, search="_") == ["100% wool_jersey"]
        assert _titles(client, search="wool_j") == ["100% wool_jersey"]
        assert _titles(client, location="%") == []

    def test_no_match_is_an_empty_list(self, client, catalogue):
        """TC-API-SRC-006 | AC-05.2 | T08 | boundary | nothing matching is an empty list, not an error"""
        assert client.get(LISTINGS, params={"search": "zzzz"}).json() == []

    def test_word_limits(self):
        """TC-API-SRC-007 | AC-18.1 | T16 | boundary | at most 8 words of 40 characters each are used"""
        assert len(search_words(" ".join(["word"] * 20))) == 8
        assert search_words("x" * 100) == ["x" * 40]
        assert escape_like("50%_off\\") == "50\\%\\_off\\\\"

    def test_brand_is_saved_and_returned(self, client, db_session, monkeypatch):
        """TC-API-SRC-008 | AC-04.1 | T08 | positive | the optional brand is stored trimmed, returned, and limited to 60 characters"""
        install_fake_cloudinary(monkeypatch)
        user = make_user(db_session)
        created = client.post(LISTINGS, data=listing_form(brand="  Yonex  "), headers=auth_headers(user))
        assert created.status_code == 201 and created.json()["brand"] == "Yonex"
        assert client.post(LISTINGS, data=listing_form(title="No brand"), headers=auth_headers(user)).json()["brand"] is None
        assert client.post(LISTINGS, data=listing_form(title="Long", brand="b" * 61), headers=auth_headers(user)).status_code == 422


class TestNeverExpire:
    def test_new_needs_use_their_own_expiry_setting(self, client, db_session, monkeypatch):
        """TC-API-EXP-001 | AC-14.1 | T15 | business | needs expire after NEED_EXPIRY_DAYS, separately from the listing review period"""
        from tests.support import need_payload

        monkeypatch.setattr(settings, "need_expiry_days", 10)
        monkeypatch.setattr(settings, "listing_expiry_days", 99)
        body = client.post("/api/needs", json=need_payload(), headers=auth_headers(make_user(db_session))).json()
        lifetime = datetime.fromisoformat(body["expires_at"]) - datetime.fromisoformat(body["created_at"])
        assert lifetime == timedelta(days=10)

    def test_admin_review_list_uses_the_posting_date(self, client, db_session):
        """TC-API-EXP-002 | AC-12.5 | T12 | business | "due for review" lists listings older than the review period, oldest first, judged by created_at and never by expires_at"""
        admin = make_user(db_session, is_admin=True)
        owner = make_user(db_session)
        now = datetime.utcnow()
        days = settings.listing_expiry_days
        add_listing(db_session, owner, title="older", created_at=now - timedelta(days=days + 20), expires_at=now + timedelta(days=3650))
        add_listing(db_session, owner, title="old", created_at=now - timedelta(days=days + 1), expires_at=now + timedelta(days=3650))
        add_listing(db_session, owner, title="fresh", created_at=now - timedelta(days=1), expires_at=now - timedelta(days=1))
        due = client.get(ADMIN_LISTINGS, params={"review": "due"}, headers=auth_headers(admin)).json()
        assert [item["title"] for item in due["items"]] == ["older", "old"] and due["total"] == 2
        everything = client.get(ADMIN_LISTINGS, headers=auth_headers(admin)).json()
        assert {item["title"]: item["review_due"] for item in everything["items"]} == {"older": True, "old": True, "fresh": False}

    def test_review_filter_values(self, client, db_session):
        """TC-API-EXP-003 | AC-12.5 | T12 | boundary | only review=due is accepted"""
        admin = make_user(db_session, is_admin=True)
        assert client.get(ADMIN_LISTINGS, params={"review": "soon"}, headers=auth_headers(admin)).status_code == 422


class TestMemberEmails:
    def _html(self, request):
        return request["json"]["htmlContent"]

    def test_the_owner_is_emailed_about_an_enquiry_without_contact_details(self, client, db_session, brevo):
        """TC-EML-MEM-001 | AC-10.4 | T13 | business | the owner's email names the sender and the item, and holds no email address, phone number or message text"""
        owner, buyer = make_user(db_session), make_user(db_session)
        buyer.name = "Ann Buyer"
        db_session.commit()
        listing = add_listing(db_session, owner, title="Yonex racket")
        client.post(f"{INTERESTS}/listing/{listing.id}", json={"message": "secret words"}, headers=auth_headers(buyer))
        (notice,) = [r for r in brevo.requests if r["json"]["to"][0]["email"] == owner.email]
        html = self._html(notice)
        assert notice["json"]["subject"] == "New enquiry: Yonex racket"
        assert "Ann Buyer" in html and "Yonex racket" in html
        for hidden in (buyer.email, buyer.phone, owner.phone, "secret words"):
            assert hidden not in html
        assert "replyTo" not in notice["json"]

    def test_accept_and_decline_email_the_buyer(self, client, db_session, brevo):
        """TC-EML-MEM-002 | AC-09.4 | T10 | positive | accepting and declining each email the buyer; a decline carries the owner's short reply"""
        owner, buyer, other = make_user(db_session), make_user(db_session), make_user(db_session)
        listing = add_listing(db_session, owner, title="Bat")
        first = add_interest(db_session, listing, buyer)
        second = add_interest(db_session, listing, other)
        client.patch(f"{INTERESTS}/{first.id}/accept", headers=auth_headers(owner))
        client.patch(f"{INTERESTS}/{second.id}/reject", json={"reply": "Already given away"}, headers=auth_headers(owner))
        accepted, declined = brevo.requests
        assert accepted["json"]["to"][0]["email"] == buyer.email and accepted["json"]["subject"] == "Enquiry accepted: Bat"
        assert declined["json"]["to"][0]["email"] == other.email and "Already given away" in self._html(declined)
        assert owner.email not in self._html(accepted) and owner.phone not in self._html(accepted)

    def test_a_chat_message_emails_once_and_never_the_text(self, client, db_session, brevo):
        """TC-EML-MEM-003 | AC-10.4 | T13 | business | the first unread message sends one email that says a message arrived, never what it says; more messages send none"""
        owner, buyer = make_user(db_session), make_user(db_session)
        listing = add_listing(db_session, owner, title="Bat")
        chat = add_interest(db_session, listing, buyer, status=InterestStatus.ACCEPTED)
        for body in ("my number is 9999999999", "second message"):
            client.post(f"{INTERESTS}/{chat.id}/messages", json={"body": body}, headers=auth_headers(buyer))
        (notice,) = brevo.requests
        assert notice["json"]["to"][0]["email"] == owner.email
        assert "9999999999" not in self._html(notice) and "second message" not in self._html(notice)

    def test_links_only_when_the_site_address_is_set(self, client, db_session, brevo, monkeypatch):
        """TC-EML-MEM-004 | AC-09.4 | T01 | boundary | with FRONTEND_BASE_URL set the email links into the site; without it there is no link"""
        owner, buyer = make_user(db_session), make_user(db_session)
        listing = add_listing(db_session, owner)
        first = add_interest(db_session, listing, buyer)
        client.patch(f"{INTERESTS}/{first.id}/accept", headers=auth_headers(owner))
        assert "<a href" not in self._html(brevo.requests[-1])
        other = make_user(db_session)
        second = add_interest(db_session, listing, other)
        monkeypatch.setattr(settings, "frontend_base_url", "https://example.test/")
        client.patch(f"{INTERESTS}/{second.id}/accept", headers=auth_headers(owner))
        assert f'href="https://example.test/chats/{second.id}"' in self._html(brevo.requests[-1])

    def test_a_failed_member_email_is_kept_for_an_admin(self, client, db_session, brevo):
        """TC-EML-MEM-005 | AC-09.1 | T10 | negative | when the provider refuses a member email the action still succeeds and the email is stored for retry"""
        from app.models import FailedEmail

        brevo.status = 500
        owner, buyer = make_user(db_session), make_user(db_session)
        listing = add_listing(db_session, owner)
        first = add_interest(db_session, listing, buyer)
        assert client.patch(f"{INTERESTS}/{first.id}/accept", headers=auth_headers(owner)).status_code == 200
        (row,) = db_session.scalars(select(FailedEmail)).all()
        assert row.to_email == buyer.email


class TestDigest:
    @pytest.fixture(autouse=True)
    def enabled(self, monkeypatch):
        monkeypatch.setattr(settings, "digest_enabled", True)
        monkeypatch.setattr(settings, "frontend_base_url", "https://example.test")

    def _active(self, db, **fields) -> User:
        user = make_user(db)
        user.last_seen_at = datetime.utcnow() - timedelta(days=1)
        for name, value in fields.items():
            setattr(user, name, value)
        db.commit()
        return user

    def _recipients(self, brevo):
        return sorted(r["json"]["to"][0]["email"] for r in brevo.requests)

    def test_off_by_default(self, db_session, brevo, monkeypatch):
        """TC-SVC-DIG-001 | AC-09.4 | T01 | boundary | with DIGEST_ENABLED off nothing is sent"""
        monkeypatch.setattr(settings, "digest_enabled", False)
        add_listing(db_session, self._active(db_session))
        assert digest.run_digest() == {"skipped": True, "sent": 0, "failed": 0}
        assert brevo.requests == []

    def test_who_gets_it(self, db_session, brevo):
        """TC-SVC-DIG-002 | AC-09.4 | T10 | business | only active, opted-in, confirmed, recently seen members get it, and never for their own listings alone"""
        seller = self._active(db_session)
        reader = self._active(db_session)
        self._active(db_session, digest_opt_in=False)
        self._active(db_session, email_verified_at=None)
        self._active(db_session, is_active=False)
        self._active(db_session, last_seen_at=datetime.utcnow() - timedelta(days=settings.digest_active_days + 1))
        self._active(db_session, last_seen_at=None)
        add_listing(db_session, seller, title="Fresh racket")
        result = digest.run_digest()
        assert result == {"skipped": False, "sent": 1, "failed": 0}
        assert self._recipients(brevo) == [reader.email]
        html = brevo.requests[0]["json"]["htmlContent"]
        assert "Fresh racket" in html and seller.email not in html and seller.phone not in html

    def test_once_a_day_and_only_with_news(self, db_session, brevo):
        """TC-SVC-DIG-003 | AC-09.4 | T10 | business | a second run the same day sends nothing; a day with no new listing sends nothing"""
        seller, reader = self._active(db_session), self._active(db_session)
        add_listing(db_session, seller)
        assert digest.run_digest()["sent"] == 1
        assert digest.run_digest()["sent"] == 0
        assert digest.run_digest(datetime.utcnow() + timedelta(days=2))["sent"] == 0
        assert len(brevo.requests) == 1

    def test_only_recent_active_listings(self, db_session, brevo):
        """TC-SVC-DIG-004 | AC-09.4 | T10 | boundary | listings older than a day, or no longer available, are not news"""
        seller, reader = self._active(db_session), self._active(db_session)
        add_listing(db_session, seller, title="Old", created_at=datetime.utcnow() - timedelta(hours=30))
        add_listing(db_session, seller, title="Sold", status=ListingStatus.SOLD)
        assert digest.run_digest()["sent"] == 0

    def test_recipient_cap(self, db_session, brevo, monkeypatch):
        """TC-SVC-DIG-005 | AC-09.4 | T01 | boundary | one run emails at most DIGEST_MAX_RECIPIENTS members"""
        monkeypatch.setattr(settings, "digest_max_recipients", 2)
        seller = self._active(db_session, digest_opt_in=False)
        for _ in range(4):
            self._active(db_session)
        add_listing(db_session, seller)
        assert digest.run_digest()["sent"] == 2

    def test_a_failed_send_does_not_stop_the_run(self, db_session, brevo):
        """TC-SVC-DIG-006 | AC-09.1 | T10 | negative | a refused email is counted and stored, and the run carries on"""
        from app.models import FailedEmail

        brevo.status = 500
        seller = self._active(db_session, digest_opt_in=False)
        self._active(db_session)
        self._active(db_session)
        add_listing(db_session, seller)
        assert digest.run_digest() == {"skipped": False, "sent": 0, "failed": 2}
        assert len(db_session.scalars(select(FailedEmail)).all()) == 2

    def test_unsubscribe_link_works_once_clicked(self, client, db_session, brevo):
        """TC-SVC-DIG-007 | AC-09.4 | T10 | business | the email carries a signed link and a List-Unsubscribe header; posting its token switches the digest off"""
        seller, reader = self._active(db_session, digest_opt_in=False), self._active(db_session)
        add_listing(db_session, seller)
        digest.run_digest()
        body = brevo.requests[0]["json"]
        token = digest.unsubscribe_token(reader.id)
        assert f"https://example.test/unsubscribe?token={token}" in body["htmlContent"]
        assert body["headers"] == {"List-Unsubscribe": f"<https://example.test/unsubscribe?token={token}>"}
        assert client.post(UNSUBSCRIBE, json={"token": token}).status_code == 200
        db_session.refresh(reader)
        assert reader.digest_opt_in is False

    @pytest.mark.parametrize("token", ["1.wrong", "abc.def", "999999.0000", "no-dot-at-all"])
    def test_a_forged_token_changes_nothing(self, client, db_session, token):
        """TC-SVC-DIG-008 | AC-17.1 | T13 | negative | a token that was not signed by us is refused and nobody is unsubscribed"""
        user = self._active(db_session)
        assert client.post(UNSUBSCRIBE, json={"token": token}).status_code == 400
        db_session.refresh(user)
        assert user.digest_opt_in is True

    def test_a_token_only_works_for_its_own_member(self, client, db_session):
        """TC-SVC-DIG-009 | AC-17.1 | T13 | negative | one member's signature cannot unsubscribe another"""
        a, b = self._active(db_session), self._active(db_session)
        forged = f"{b.id}.{digest.unsubscribe_token(a.id).split('.')[1]}"
        assert client.post(UNSUBSCRIBE, json={"token": forged}).status_code == 400
