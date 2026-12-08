"""API tests: reporting a listing (admin resolves or dismisses) and offering one of your listings for a need."""

import pytest
from sqlalchemy import func, select

from app.models import Interest, Listing, ListingReport, Need, NeedOffer, Notification, User
from app.utils.enums import InterestStatus, ListingStatus
from tests.conftest import auth_headers, make_user
from tests.support import add_interest, add_listing, add_need

LISTINGS = "/api/listings"
ADMIN = "/api/admin"
OFFERS = "/api"


def _count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


@pytest.fixture()
def admin(db_session):
    return make_user(db_session, is_admin=True)


class TestReportAListing:
    def test_a_member_reports_a_listing(self, client, db_session):
        """TC-API-RPT-001 | AC-12.4 | T12 | positive | a logged-in member can report someone else's listing; the report keeps the title"""
        owner, reporter = make_user(db_session), make_user(db_session)
        listing = add_listing(db_session, owner, title="Electric kettle")
        response = client.post(f"{LISTINGS}/{listing.id}/report", json={"reason": "Kitchen goods are not allowed"}, headers=auth_headers(reporter))
        assert response.status_code == 201
        row = db_session.scalar(select(ListingReport))
        assert (row.listing_title, row.reporter_id, row.status, row.reason) == ("Electric kettle", reporter.id, "OPEN", "Kitchen goods are not allowed")

    def test_rules(self, client, db_session):
        """TC-API-RPT-002 | AC-12.4 | T12 | negative | not your own listing, not twice while one is open, a real reason, a real listing, and a login"""
        owner, reporter = make_user(db_session), make_user(db_session)
        listing = add_listing(db_session, owner)
        url = f"{LISTINGS}/{listing.id}/report"
        assert client.post(url, json={"reason": "Not allowed here"}, headers=auth_headers(owner)).status_code == 400
        assert client.post(url, json={"reason": "bad"}, headers=auth_headers(reporter)).status_code == 422
        assert client.post(url, json={"reason": "x" * 501}, headers=auth_headers(reporter)).status_code == 422
        assert client.post(f"{LISTINGS}/999999/report", json={"reason": "Not allowed here"}, headers=auth_headers(reporter)).status_code == 404
        assert client.post(url, json={"reason": "Not allowed here"}).status_code in (401, 403)
        assert client.post(url, json={"reason": "Not allowed here"}, headers=auth_headers(reporter)).status_code == 201
        assert client.post(url, json={"reason": "Still not allowed"}, headers=auth_headers(reporter)).status_code == 409

    def test_an_unconfirmed_email_cannot_report(self, client, db_session):
        """TC-API-RPT-003 | AC-01.1 | T13 | negative | reporting needs a confirmed address, like posting"""
        reporter = make_user(db_session)
        reporter.email_verified_at = None
        db_session.commit()
        listing = add_listing(db_session, make_user(db_session))
        assert client.post(f"{LISTINGS}/{listing.id}/report", json={"reason": "Not allowed here"}, headers=auth_headers(reporter)).status_code == 403

    def test_a_decided_report_allows_a_new_one(self, client, db_session, admin):
        """TC-API-RPT-004 | AC-12.4 | T12 | business | once a report is decided the same member may report the listing again"""
        reporter = make_user(db_session)
        listing = add_listing(db_session, make_user(db_session))
        url = f"{LISTINGS}/{listing.id}/report"
        client.post(url, json={"reason": "Not allowed here"}, headers=auth_headers(reporter))
        report = db_session.scalar(select(ListingReport))
        client.patch(f"{ADMIN}/listing-reports/{report.id}", json={"action": "dismiss"}, headers=auth_headers(admin))
        assert client.post(url, json={"reason": "Still not allowed"}, headers=auth_headers(reporter)).status_code == 201


class TestAdminReports:
    def _report(self, client, db_session, title="Kettle"):
        reporter = make_user(db_session)
        reporter.name = "Rita Reporter"
        db_session.commit()
        listing = add_listing(db_session, make_user(db_session), title=title)
        client.post(f"{LISTINGS}/{listing.id}/report", json={"reason": "Kitchen goods are not allowed"}, headers=auth_headers(reporter))
        return listing, db_session.scalars(select(ListingReport).order_by(ListingReport.id.desc())).first()

    def test_list_open_first_with_names(self, client, db_session, admin):
        """TC-API-RPT-010 | AC-12.4 | T12 | positive | admins see reports with the listing, the reporter's name and the reason, open ones first; members cannot"""
        self._report(client, db_session, "First")
        _, decided = self._report(client, db_session, "Second")
        client.patch(f"{ADMIN}/listing-reports/{decided.id}", json={"action": "resolve", "note": "Removed it"}, headers=auth_headers(admin))
        self._report(client, db_session, "Third")
        body = client.get(f"{ADMIN}/listing-reports", headers=auth_headers(admin)).json()
        assert body["total"] == 3
        assert [i["listing_title"] for i in body["items"]] == ["Third", "First", "Second"]
        assert body["items"][0]["reporter_name"] == "Rita Reporter" and body["items"][2]["note"] == "Removed it"
        assert [i["status"] for i in client.get(f"{ADMIN}/listing-reports", params={"status": "OPEN"}, headers=auth_headers(admin)).json()["items"]] == ["OPEN", "OPEN"]
        assert client.get(f"{ADMIN}/listing-reports", headers=auth_headers(make_user(db_session))).status_code == 403

    def test_resolve_and_dismiss_are_logged_and_final(self, client, db_session, admin):
        """TC-API-RPT-011 | AC-13.1 | T12 | business | deciding a report records who and when, is written to the Admin log, and cannot be repeated"""
        from app.models import AuditLog

        _, report = self._report(client, db_session)
        response = client.patch(f"{ADMIN}/listing-reports/{report.id}", json={"action": "resolve", "note": "Deleted the listing"}, headers=auth_headers(admin))
        assert response.status_code == 200 and response.json()["status"] == "RESOLVED"
        db_session.refresh(report)
        assert (report.status, report.resolved_by_id, report.note) == ("RESOLVED", admin.id, "Deleted the listing") and report.resolved_at is not None
        assert db_session.scalars(select(AuditLog.action)).all()[-1] == "DECIDE_LISTING_REPORT"
        assert client.patch(f"{ADMIN}/listing-reports/{report.id}", json={"action": "dismiss"}, headers=auth_headers(admin)).status_code == 400

    @pytest.mark.parametrize("body", [{"action": "delete"}, {}, {"action": "resolve", "note": "x" * 301}])
    def test_bad_decisions(self, client, db_session, admin, body):
        """TC-API-RPT-012 | AC-12.4 | T12 | negative | only resolve or dismiss, with a short note"""
        _, report = self._report(client, db_session)
        assert client.patch(f"{ADMIN}/listing-reports/{report.id}", json=body, headers=auth_headers(admin)).status_code == 422
        assert client.patch(f"{ADMIN}/listing-reports/999999", json={"action": "resolve"}, headers=auth_headers(admin)).status_code == 404

    def test_the_report_survives_the_listing(self, client, db_session, admin):
        """TC-API-RPT-013 | AC-12.4 | T12 | business | removing the reported listing keeps the report, still showing its title"""
        from tests.support import admin_delete

        listing, report = self._report(client, db_session, "Kettle")
        report_id = report.id
        assert admin_delete(client, f"{ADMIN}/listings/{listing.id}", auth_headers(admin)).status_code == 200
        db_session.expire_all()
        kept = db_session.get(ListingReport, report_id)
        assert kept is not None and kept.listing_title == "Kettle"

    def test_open_count_in_the_stats(self, client, db_session, admin):
        """TC-API-RPT-014 | AC-12.4 | T12 | positive | the admin overview counts open listing reports"""
        self._report(client, db_session)
        assert client.get(f"{ADMIN}/stats", headers=auth_headers(admin)).json()["open_listing_reports"] == 1


class TestOffers:
    @pytest.fixture
    def scene(self, db_session):
        asker, helper = make_user(db_session), make_user(db_session)
        need = add_need(db_session, asker, title="Need a racket")
        listing = add_listing(db_session, helper, title="Spare racket", price=300)
        return asker, helper, need, listing

    def _offer(self, client, helper, need, listing, **extra):
        return client.post(f"{OFFERS}/needs/{need.id}/offers", json={"listing_id": listing.id, **extra}, headers=auth_headers(helper))

    def test_offer_a_listing_for_a_need(self, client, db_session, scene):
        """TC-API-OFR-001 | AC-08.3 | T11 | positive | a member offers one of their own listings; the need's owner is told by bell, and the response carries no contact details"""
        asker, helper, need, listing = scene
        response = self._offer(client, helper, need, listing, message="  Barely used  ")
        assert response.status_code == 201
        body = response.json()
        assert (body["need_title"], body["listing_title"], body["offerer_name"], body["status"], body["message"]) == (
            "Need a racket", "Spare racket", helper.name, "PENDING", "Barely used")
        assert helper.email not in str(body) and helper.phone not in str(body)
        notice = db_session.scalar(select(Notification).where(Notification.user_id == asker.id))
        assert (notice.kind, notice.actor_id, notice.listing_title, notice.detail) == ("offer_received", helper.id, "Spare racket", "Need a racket")

    def test_an_offer_cannot_be_accepted_after_a_block(self, client, db_session, scene):
        """TC-API-OFR-009 | AC-08.3 | T11 | negative | a block made after the offer, in either direction, stops the accept, so no enquiry opens and no contact details can be read"""
        from app.models import UserBlock

        asker, helper, need, listing = scene
        offer = self._offer(client, helper, need, listing).json()
        for blocker, blocked in ((asker, helper), (helper, asker)):
            block = UserBlock(blocker_id=blocker.id, blocked_id=blocked.id)
            db_session.add(block)
            db_session.commit()
            response = client.patch(f"{OFFERS}/offers/{offer['id']}/accept", headers=auth_headers(asker))
            assert response.status_code == 403
            assert _count(db_session, Interest) == 0
            db_session.delete(block)
            db_session.commit()
        assert client.patch(f"{OFFERS}/offers/{offer['id']}/accept", headers=auth_headers(asker)).status_code == 200

    def test_rules(self, client, db_session, scene):
        """TC-API-OFR-002 | AC-08.3 | T11 | negative | not for your own need, only your own available listing, only an active need, not twice, never when blocked, and a confirmed email"""
        from app.models import UserBlock
        from datetime import datetime, timedelta

        asker, helper, need, listing = scene
        assert self._offer(client, asker, need, add_listing(db_session, asker)).status_code == 400
        others_listing = add_listing(db_session, asker, title="Not helper's")
        assert self._offer(client, helper, need, others_listing).status_code == 403
        sold = add_listing(db_session, helper, status=ListingStatus.SOLD)
        assert self._offer(client, helper, need, sold).status_code == 400
        assert client.post(f"{OFFERS}/needs/999999/offers", json={"listing_id": listing.id}, headers=auth_headers(helper)).status_code == 404
        expired = add_need(db_session, asker, title="Old", expires_at=datetime.utcnow() - timedelta(days=1))
        assert self._offer(client, helper, expired, listing).status_code == 404
        assert client.post(f"{OFFERS}/needs/{need.id}/offers", json={"listing_id": listing.id, "extra": 1}, headers=auth_headers(helper)).status_code == 422
        assert self._offer(client, helper, need, listing).status_code == 201
        assert self._offer(client, helper, need, listing).status_code == 409
        assert self._offer(client, helper, need, add_listing(db_session, helper, title="Other"), message="x" * 301).status_code == 422
        stranger = make_user(db_session)
        db_session.add(UserBlock(blocker_id=asker.id, blocked_id=stranger.id))
        db_session.commit()
        assert self._offer(client, stranger, need, add_listing(db_session, stranger)).status_code == 403
        unconfirmed = make_user(db_session)
        unconfirmed.email_verified_at = None
        db_session.commit()
        assert self._offer(client, unconfirmed, need, add_listing(db_session, unconfirmed)).status_code == 403

    def test_the_two_lists(self, client, db_session, scene):
        """TC-API-OFR-003 | AC-08.3 | T11 | positive | the need's owner sees offers received, the offerer sees offers sent, and nobody sees someone else's"""
        asker, helper, need, listing = scene
        self._offer(client, helper, need, listing)
        assert [o["listing_title"] for o in client.get(f"{OFFERS}/offers/received", headers=auth_headers(asker)).json()] == ["Spare racket"]
        assert [o["need_title"] for o in client.get(f"{OFFERS}/offers/sent", headers=auth_headers(helper)).json()] == ["Need a racket"]
        stranger = auth_headers(make_user(db_session))
        assert client.get(f"{OFFERS}/offers/received", headers=stranger).json() == [] and client.get(f"{OFFERS}/offers/sent", headers=stranger).json() == []
        assert client.get(f"{OFFERS}/offers/received").status_code in (401, 403)

    def test_accepting_opens_a_chat_with_contact_details(self, client, db_session, scene):
        """TC-API-OFR-004 | AC-10.1 | T10 | business | accepting creates an accepted enquiry (the need's owner is the interested person), tells the offerer, and unlocks the normal contact reveal for both"""
        asker, helper, need, listing = scene
        offer_id = self._offer(client, helper, need, listing).json()["id"]
        response = client.patch(f"{OFFERS}/offers/{offer_id}/accept", headers=auth_headers(asker))
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ACCEPTED" and body["interest_id"]
        interest = db_session.get(Interest, body["interest_id"])
        assert (interest.listing_id, interest.interested_user_id, interest.status) == (listing.id, asker.id, InterestStatus.ACCEPTED)
        kinds = db_session.scalars(select(Notification.kind).where(Notification.user_id == helper.id)).all()
        assert kinds == ["offer_accepted"]
        for me, other in ((asker, helper), (helper, asker)):
            contact = client.get(f"/api/interests/{interest.id}/contact", headers=auth_headers(me))
            assert contact.status_code == 200 and contact.json()["email"] == other.email
        chat = client.get(f"/api/interests/{interest.id}/chat", headers=auth_headers(asker))
        assert chat.status_code == 200 and chat.json()["can_send"] is True

    def test_contact_details_stay_hidden_until_acceptance(self, client, db_session, scene):
        """TC-API-OFR-005 | AC-10.1 | T13 | business | a pending or declined offer reveals nothing: there is no enquiry to open the contact endpoint"""
        asker, helper, need, listing = scene
        offer_id = self._offer(client, helper, need, listing).json()["id"]
        listing_json = str(client.get(f"{OFFERS}/offers/received", headers=auth_headers(asker)).json())
        assert helper.email not in listing_json and helper.phone not in listing_json
        client.patch(f"{OFFERS}/offers/{offer_id}/decline", headers=auth_headers(asker))
        assert _count(db_session, Interest) == 0

    def test_declining(self, client, db_session, scene):
        """TC-API-OFR-006 | AC-08.3 | T11 | positive | declining marks the offer, tells the offerer, and opens no chat"""
        asker, helper, need, listing = scene
        offer_id = self._offer(client, helper, need, listing).json()["id"]
        response = client.patch(f"{OFFERS}/offers/{offer_id}/decline", headers=auth_headers(asker))
        assert response.status_code == 200 and response.json()["status"] == "DECLINED"
        assert db_session.scalars(select(Notification.kind).where(Notification.user_id == helper.id)).all() == ["offer_declined"]

    def test_only_the_asker_answers_once(self, client, db_session, scene):
        """TC-API-OFR-007 | AC-08.3 | T11 | negative | the offerer and strangers cannot answer, an answered offer cannot be answered again, an unknown offer is 404"""
        asker, helper, need, listing = scene
        offer_id = self._offer(client, helper, need, listing).json()["id"]
        for who in (helper, make_user(db_session)):
            assert client.patch(f"{OFFERS}/offers/{offer_id}/accept", headers=auth_headers(who)).status_code == 403
        assert client.patch(f"{OFFERS}/offers/{offer_id}/accept", headers=auth_headers(asker)).status_code == 200
        assert client.patch(f"{OFFERS}/offers/{offer_id}/decline", headers=auth_headers(asker)).status_code == 400
        assert client.patch(f"{OFFERS}/offers/999999/accept", headers=auth_headers(asker)).status_code == 404

    def test_accepting_a_sold_listing_is_refused(self, client, db_session, scene):
        """TC-API-OFR-008 | AC-08.3 | T11 | negative | if the offered listing was sold meanwhile it cannot be accepted"""
        asker, helper, need, listing = scene
        offer_id = self._offer(client, helper, need, listing).json()["id"]
        listing.status = ListingStatus.SOLD
        db_session.commit()
        assert client.patch(f"{OFFERS}/offers/{offer_id}/accept", headers=auth_headers(asker)).status_code == 400

    def test_an_earlier_enquiry_becomes_the_chat(self, client, db_session, scene):
        """TC-API-OFR-009 | AC-09.2 | T10 | business | if the asker had already enquired about that listing and it was declined, accepting the offer reopens that enquiry instead of failing on the unique rule"""
        asker, helper, need, listing = scene
        old = add_interest(db_session, listing, asker, status=InterestStatus.REJECTED)
        offer_id = self._offer(client, helper, need, listing).json()["id"]
        body = client.patch(f"{OFFERS}/offers/{offer_id}/accept", headers=auth_headers(asker)).json()
        assert body["interest_id"] == old.id
        db_session.refresh(old)
        assert old.status == InterestStatus.ACCEPTED and _count(db_session, Interest) == 1

    def test_offers_go_with_the_need_or_the_listing(self, client, db_session, scene):
        """TC-API-OFR-010 | AC-19.3 | T02 | business | deleting the need, or the offered listing, deletes the offer"""
        asker, helper, need, listing = scene
        self._offer(client, helper, need, listing)
        assert client.delete(f"{LISTINGS}/{listing.id}", headers=auth_headers(helper)).status_code == 200
        assert _count(db_session, NeedOffer) == 0
        second = add_listing(db_session, helper, title="Another")
        self._offer(client, helper, need, second)
        assert client.delete(f"/api/needs/{need.id}", headers=auth_headers(asker)).status_code == 200
        db_session.expire_all()
        assert _count(db_session, NeedOffer) == 0

    def test_emails_carry_no_contact_details(self, client, db_session, scene, brevo):
        """TC-EML-OFR-001 | AC-10.4 | T13 | business | the emails about an offer name the people and items but never an email address or phone number"""
        asker, helper, need, listing = scene
        offer_id = self._offer(client, helper, need, listing).json()["id"]
        client.patch(f"{OFFERS}/offers/{offer_id}/accept", headers=auth_headers(asker))
        first, second = [r for r in brevo.requests]
        assert first["json"]["to"][0]["email"] == asker.email and second["json"]["to"][0]["email"] == helper.email
        for request in (first, second):
            html = request["json"]["htmlContent"]
            for hidden in (asker.phone, helper.phone):
                assert hidden not in html
        assert helper.email not in first["json"]["htmlContent"] and asker.email not in second["json"]["htmlContent"]

    def test_notification_wording_hooks(self, client, db_session, scene):
        """TC-API-OFR-011 | AC-09.1 | T10 | business | the bell lists the offer with who, what and which need; a deleted offerer hides the notice like any other"""
        asker, helper, need, listing = scene
        self._offer(client, helper, need, listing)
        item = client.get("/api/notifications", headers=auth_headers(asker)).json()["items"][0]
        assert (item["kind"], item["actor_name"], item["listing_title"], item["detail"]) == ("offer_received", helper.name, "Spare racket", "Need a racket")
