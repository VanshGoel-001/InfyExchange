"""API tests: a member's downloadable copy of their own data, and deleting their account."""

import re
from datetime import datetime

from sqlalchemy import func, select

from app.models import (
    AuditLog, EmailCode, FailedEmail, Interest, Listing, Message, Need, Notification, PhoneHistory, Removal, Report, User, UserBlock,
)
from app.services.notify import notify
from app.utils.enums import InterestStatus
from tests.conftest import auth_headers, make_user
from tests.support import add_image, add_interest, add_listing, add_need

ME = "/api/users/me"


def _count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def _delete(client, user, **body):
    return client.request("DELETE", ME, headers=auth_headers(user), json=body)


class TestExport:
    def test_a_copy_of_my_own_data(self, client, db_session):
        """TC-API-DAT-001 | AC-22.5 | T13 | positive | the export is a JSON attachment with my profile, listings, needs, enquiries and my own messages"""
        me, other = make_user(db_session), make_user(db_session)
        add_listing(db_session, me, title="My racket")
        add_need(db_session, me, title="My need")
        sent = add_interest(db_session, add_listing(db_session, other, title="Their bat"), me, status=InterestStatus.ACCEPTED, message="Is it free?")
        db_session.add(Message(interest_id=sent.id, sender_id=me.id, body="Hello from me", created_at=datetime.utcnow()))
        db_session.add(Message(interest_id=sent.id, sender_id=other.id, body="Secret reply from them", created_at=datetime.utcnow()))
        db_session.add(PhoneHistory(user_id=me.id, old_phone=None, new_phone=me.phone))
        db_session.commit()
        response = client.get(f"{ME}/export", headers=auth_headers(me))
        assert response.status_code == 200
        assert "attachment" in response.headers["content-disposition"] and response.headers["cache-control"] == "no-store"
        body = response.json()
        assert body["profile"]["email"] == me.email and body["profile"]["phone"] == me.phone
        assert [item["title"] for item in body["listings"]] == ["My racket"]
        assert [item["title"] for item in body["needs"]] == ["My need"]
        assert body["enquiries_sent"][0]["listing"] == "Their bat" and body["enquiries_sent"][0]["message"] == "Is it free?"
        assert [m["text"] for m in body["messages_you_wrote"]] == ["Hello from me"]
        assert body["phone_history"][0]["to"] == me.phone

    def test_nothing_of_another_member_is_in_it(self, client, db_session):
        """TC-API-DAT-002 | AC-10.4 | T13 | business | no other member's email, phone, name or message text appears anywhere in the export"""
        me, other = make_user(db_session), make_user(db_session)
        other.name = "Zed Unique"
        db_session.commit()
        mine = add_listing(db_session, me)
        buyer_row = add_interest(db_session, mine, other, status=InterestStatus.ACCEPTED, message="Words from the buyer")
        add_interest(db_session, add_listing(db_session, other), me, status=InterestStatus.ACCEPTED)
        db_session.add(Message(interest_id=buyer_row.id, sender_id=other.id, body="Private chat text", created_at=datetime.utcnow()))
        db_session.commit()
        text = client.get(f"{ME}/export", headers=auth_headers(me)).text
        for hidden in (other.email, other.phone, "Zed Unique", "Private chat text", "Words from the buyer"):
            assert hidden not in text, hidden
        assert '"enquiries_received"' in text

    def test_needs_login(self, client):
        """TC-API-DAT-003 | AC-03.2 | T06 | negative | the export is for the logged-in member only"""
        assert client.get(f"{ME}/export").status_code in (401, 403)


class TestDelete:
    def _everything(self, db):
        me, other = make_user(db), make_user(db)
        listing = add_listing(db, me, title="Mine")
        add_image(db, listing, public_id="mine-1")
        add_need(db, me, title="My need")
        add_interest(db, listing, other, message="Interested")
        theirs = add_listing(db, other, title="Theirs")
        mine_as_buyer = add_interest(db, theirs, me, status=InterestStatus.ACCEPTED)
        db.add(Message(interest_id=mine_as_buyer.id, sender_id=me.id, body="hi", created_at=datetime.utcnow()))
        db.add(Message(interest_id=mine_as_buyer.id, sender_id=other.id, body="hello", created_at=datetime.utcnow()))
        db.add(UserBlock(blocker_id=me.id, blocked_id=other.id))
        db.add(Report(reporter_id=other.id, reported_user_id=me.id, interest_id=mine_as_buyer.id, reason="spam spam spam", created_at=datetime.utcnow()))
        db.add(PhoneHistory(user_id=me.id, old_phone=None, new_phone=me.phone))
        db.add(AuditLog(actor_id=me.id, action="X", target_type="Y", created_at=datetime.utcnow()))
        db.add(FailedEmail(to_email=me.email, subject="s", html="h", error="e", attempts=1, created_at=datetime.utcnow(), last_attempt_at=datetime.utcnow()))
        notify(db, me.id, "enquiry_received", "x")
        notify(db, other.id, "new_message", "y", actor_id=me.id)
        db.commit()
        return me, other, theirs

    def test_a_wrong_password_deletes_nothing(self, client, db_session):
        """TC-API-DAT-010 | AC-22.5 | T04 | negative | without the right password the account is untouched"""
        me, _, _ = self._everything(db_session)
        for body in ({}, {"password": "wrong-pass1"}, {"code": "123456"}):
            assert _delete(client, me, **body).status_code == 422
        assert db_session.get(User, me.id) is not None and _count(db_session, Listing) == 2

    def test_deletes_everything_of_the_member_and_nothing_else(self, client, db_session, no_cloudinary_on_admin_delete):
        """TC-API-DAT-011 | AC-22.5 | T13 | business | the member, their listings, needs, enquiries, messages, notifications, reports, blocks, history and failed emails go; another member's data stays; Cloudinary files are removed"""
        me, other, _ = self._everything(db_session)
        me.avatar_url, me.avatar_public_id = "https://x/a.webp", "avatars/me"
        db_session.commit()
        my_id = me.id
        assert _delete(client, me, password="Passw0rd1").status_code == 200
        db_session.expire_all()
        assert db_session.get(User, my_id) is None
        assert db_session.scalars(select(Listing.title)).all() == ["Theirs"]
        assert _count(db_session, Need) == 0 and _count(db_session, Interest) == 0
        assert _count(db_session, Message) == 0 and _count(db_session, Report) == 0 and _count(db_session, UserBlock) == 0
        assert _count(db_session, PhoneHistory) == 0 and _count(db_session, FailedEmail) == 0
        assert set(db_session.scalars(select(Notification.user_id)).all()) == {other.id}
        assert db_session.get(User, other.id) is not None
        assert sorted(no_cloudinary_on_admin_delete) == ["avatars/me", "mine-1"]

    def test_records_stay_without_a_link_to_the_member(self, client, db_session):
        """TC-API-DAT-012 | AC-13.1 | T12 | business | the Admin log and the removal record are kept, with no member attached"""
        me, _, _ = self._everything(db_session)
        assert _delete(client, me, password="Passw0rd1").status_code == 200
        db_session.expire_all()
        assert db_session.scalar(select(AuditLog.actor_id)) is None
        rows = db_session.scalars(select(Removal)).all()
        assert sorted((r.kind, r.title, r.reason, r.owner_id) for r in rows) == [
            ("LISTING", "Mine", "OWNER_DELETED", None), ("NEED", "My need", "OWNER_DELETED", None)]

    def test_people_waiting_on_a_deleted_listing_are_told(self, client, db_session):
        """TC-API-DAT-013 | AC-09.1 | T10 | business | a buyer with an open enquiry on one of the member's listings gets a notice, and the notice that named the deleted member no longer does"""
        me, other, _ = self._everything(db_session)
        assert _delete(client, me, password="Passw0rd1").status_code == 200
        db_session.expire_all()
        notices = db_session.scalars(select(Notification).where(Notification.user_id == other.id)).all()
        assert "enquiry_closed" in [n.kind for n in notices]
        assert all(n.actor_id is None for n in notices)

    def test_the_old_token_stops_working(self, client, db_session):
        """TC-API-DAT-014 | AC-03.2 | T06 | business | after deletion the member's token and password are refused"""
        me, _, _ = self._everything(db_session)
        headers = auth_headers(me)
        email = me.email
        assert _delete(client, me, password="Passw0rd1").status_code == 200
        assert client.get(ME, headers=headers).status_code == 401
        assert client.post("/api/auth/login", json={"email": email, "password": "Passw0rd1"}).status_code == 401

    def test_the_only_admin_cannot_delete_themselves(self, client, db_session):
        """TC-API-DAT-015 | AC-12.2 | T12 | negative | the last active admin is refused; with another admin it works"""
        admin = make_user(db_session, is_admin=True)
        assert _delete(client, admin, password="Passw0rd1").status_code == 409
        assert db_session.get(User, admin.id) is not None
        make_user(db_session, is_admin=True)
        assert _delete(client, admin, password="Passw0rd1").status_code == 200

    def test_a_google_account_confirms_with_an_emailed_code(self, client, db_session, brevo):
        """TC-API-DAT-016 | AC-21.1 | T04 | business | an account without a password gets a code by email and deletes with it; a password account is told to use its password"""
        google = make_user(db_session)
        google.password_hash = None
        db_session.commit()
        google_id = google.id
        assert client.post(f"{ME}/delete-code", headers=auth_headers(google)).json() == {"sent": True}
        code = re.search(r"<b>(\d{6})</b>", brevo.requests[-1]["json"]["htmlContent"]).group(1)
        assert "Confirm deleting" in brevo.requests[-1]["json"]["subject"]
        assert _delete(client, google, code="000000" if code != "000000" else "111111").status_code == 422
        assert _delete(client, google, code=code).status_code == 200
        db_session.expire_all()
        assert db_session.get(User, google_id) is None and _count(db_session, EmailCode) == 0
        member = make_user(db_session)
        assert client.post(f"{ME}/delete-code", headers=auth_headers(member)).status_code == 400

    def test_a_code_is_asked_for_only_once_a_minute(self, client, db_session, brevo):
        """TC-API-DAT-017 | AC-17.1 | T13 | negative | asking for a second code within a minute is 429"""
        google = make_user(db_session)
        google.password_hash = None
        db_session.commit()
        assert client.post(f"{ME}/delete-code", headers=auth_headers(google)).status_code == 200
        assert client.post(f"{ME}/delete-code", headers=auth_headers(google)).status_code == 429
