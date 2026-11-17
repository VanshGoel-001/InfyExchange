"""API tests: the account changes of the "accounts" release.

Phone asked for with the first post (never verified, two changes, history kept), email confirmed with a
6-digit code before posting, password reset by code, password change, sign-out of older sessions,
last-seen tracking, profile photos and the daily-digest switch.
"""

import re
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.models import EmailCode, FailedEmail, PhoneHistory, User
from app.services import email_codes
from app.services.auth import create_access_token, verify_password
from tests.conftest import auth_headers, make_user, register_payload
from tests.support import add_listing, image_part, install_fake_cloudinary, listing_form, need_payload

ME = "/api/users/me"
PHONE = "/api/users/me/phone"
PASSWORD = "/api/users/me/password"
AVATAR = "/api/users/me/avatar"
LISTINGS = "/api/listings"
NEEDS = "/api/needs"


def _count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def _no_phone(db, verified=True) -> User:
    user = make_user(db)
    user.phone = None
    user.email_verified_at = datetime.utcnow() if verified else None
    db.commit()
    return user


def _code_from(brevo) -> str:
    return re.search(r"<b>(\d{6})</b>", brevo.requests[-1]["json"]["htmlContent"]).group(1)


class TestSignUpWithoutPhone:
    def test_registration_needs_no_phone(self, client, db_session):
        """TC-API-ACC-001 | AC-01.1 | T05 | positive | sign-up works without a phone number; the account starts with none and an unconfirmed email"""
        payload = register_payload("nophone@gmail.com")
        del payload["phone"]
        response = client.post("/api/auth/register", json=payload)
        assert response.status_code == 201
        body = response.json()
        assert (body["phone"], body["email_verified"], body["has_password"], body["phone_edits_left"]) == (None, False, True, 2)

    def test_older_clients_may_still_send_a_phone(self, client, db_session):
        """TC-API-ACC-002 | AC-01.1 | T05 | positive | a sign-up that still sends a phone (the previous SPA) is accepted and the number is saved"""
        response = client.post("/api/auth/register", json=register_payload("old@gmail.com"))
        assert response.status_code == 201 and response.json()["phone"]


class TestInlinePhone:
    def test_first_listing_saves_the_phone_once(self, client, db_session, monkeypatch):
        """TC-API-ACC-010 | AC-04.1 | T08 | business | the first post carries the phone; it is saved with a history row and later posts need none"""
        install_fake_cloudinary(monkeypatch)
        user = _no_phone(db_session)
        headers = auth_headers(user)
        assert client.post(LISTINGS, data=listing_form(phone="+91 98765 43210"), headers=headers).status_code == 201
        db_session.refresh(user)
        assert (user.phone, user.phone_edit_count) == ("9876543210", 0)
        (row,) = db_session.scalars(select(PhoneHistory)).all()
        assert (row.user_id, row.old_phone, row.new_phone) == (user.id, None, "9876543210")
        assert client.post(LISTINGS, data=listing_form(title="Second item"), headers=headers).status_code == 201

    def test_a_phone_sent_by_someone_who_has_one_is_ignored(self, client, db_session, monkeypatch):
        """TC-API-ACC-011 | AC-04.1 | T08 | business | once a number is on file, a phone in a post is ignored: it cannot be changed this way"""
        install_fake_cloudinary(monkeypatch)
        user = make_user(db_session)
        original = user.phone
        assert client.post(LISTINGS, data=listing_form(phone="9000000001"), headers=auth_headers(user)).status_code == 201
        db_session.refresh(user)
        assert user.phone == original and _count(db_session, PhoneHistory) == 0

    @pytest.mark.parametrize("phone", ["12345", "5876543210", "9" * 15, "98765abc10"])
    def test_an_invalid_phone_stops_the_post(self, client, db_session, phone):
        """TC-API-ACC-012 | AC-04.1 | T05 | negative | an invalid number is a 422 on the phone field and nothing is posted or saved"""
        user = _no_phone(db_session)
        response = client.post(NEEDS, json=need_payload(phone=phone), headers=auth_headers(user))
        assert response.status_code == 422 and response.json()["detail"].startswith("phone:")
        db_session.refresh(user)
        assert user.phone is None

    def test_a_number_used_by_someone_else_is_refused(self, client, db_session):
        """TC-API-ACC-013 | AC-19.1 | T05 | negative | a number that belongs to another account is 409 and nothing is posted"""
        other = make_user(db_session)
        user = _no_phone(db_session)
        response = client.post(NEEDS, json=need_payload(phone=other.phone), headers=auth_headers(user))
        assert response.status_code == 409
        assert client.get(f"{NEEDS}/me", headers=auth_headers(user)).json() == []

    def test_a_post_refused_for_another_reason_saves_no_phone(self, client, db_session, monkeypatch):
        """TC-API-ACC-014 | AC-04.1 | T08 | business | when the post itself is invalid the phone sent with it is not saved"""
        install_fake_cloudinary(monkeypatch)
        user = _no_phone(db_session)
        response = client.post(LISTINGS, data=listing_form(price=0, phone="9876543210"), headers=auth_headers(user))
        assert response.status_code == 400
        db_session.refresh(user)
        assert user.phone is None


class TestPhoneEdits:
    def test_two_changes_then_locked(self, client, db_session):
        """TC-API-ACC-020 | AC-22.5 | T05 | boundary | a number can be changed twice; the third change is refused and every change is in the history"""
        user = make_user(db_session)
        headers = auth_headers(user)
        first = client.patch(PHONE, json={"phone": "9000000001"}, headers=headers)
        assert (first.status_code, first.json()) == (200, {"phone": "9000000001", "edits_left": 1})
        assert client.patch(PHONE, json={"phone": "9000000002"}, headers=headers).json()["edits_left"] == 0
        third = client.patch(PHONE, json={"phone": "9000000003"}, headers=headers)
        assert third.status_code == 403
        db_session.refresh(user)
        assert user.phone == "9000000002"
        assert [h.new_phone for h in db_session.scalars(select(PhoneHistory).order_by(PhoneHistory.id))] == ["9000000001", "9000000002"]

    def test_the_same_number_uses_no_change(self, client, db_session):
        """TC-API-ACC-021 | AC-22.5 | T05 | boundary | saving the number already on file changes nothing and costs nothing"""
        user = make_user(db_session)
        response = client.patch(PHONE, json={"phone": f"+91 {user.phone}"}, headers=auth_headers(user))
        assert response.json() == {"phone": user.phone, "edits_left": 2}

    def test_the_first_number_is_free(self, client, db_session):
        """TC-API-ACC-022 | AC-22.5 | T05 | positive | adding a number to an account that has none does not use a change"""
        user = _no_phone(db_session)
        assert client.patch(PHONE, json={"phone": "9000000009"}, headers=auth_headers(user)).json() == {"phone": "9000000009", "edits_left": 2}

    def test_taken_and_invalid_numbers(self, client, db_session):
        """TC-API-ACC-023 | AC-19.1 | T05 | negative | another member's number is 409, an invalid one 422, and neither uses a change"""
        other, user = make_user(db_session), make_user(db_session)
        headers = auth_headers(user)
        assert client.patch(PHONE, json={"phone": other.phone}, headers=headers).status_code == 409
        assert client.patch(PHONE, json={"phone": "123"}, headers=headers).status_code == 422
        assert client.get(ME, headers=headers).json()["phone_edits_left"] == 2

    def test_needs_login(self, client):
        """TC-API-ACC-024 | AC-03.2 | T06 | negative | the endpoint is for the logged-in member only"""
        assert client.patch(PHONE, json={"phone": "9000000001"}).status_code in (401, 403)


class TestEmailConfirmation:
    def test_unconfirmed_accounts_cannot_post_or_enquire(self, client, db_session, monkeypatch):
        """TC-API-ACC-030 | AC-01.1 | T08 | business | until the address is confirmed, posting and enquiring are 403; browsing still works"""
        install_fake_cloudinary(monkeypatch)
        user = make_user(db_session)
        user.email_verified_at = None
        db_session.commit()
        headers = auth_headers(user)
        listing = add_listing(db_session, make_user(db_session))
        for response in (
            client.post(LISTINGS, data=listing_form(), headers=headers),
            client.post(NEEDS, json=need_payload(), headers=headers),
            client.post(f"/api/interests/listing/{listing.id}", json={}, headers=headers),
        ):
            assert response.status_code == 403 and "Confirm your email" in response.json()["detail"]
        assert client.get(LISTINGS).status_code == 200
        assert client.get(ME, headers=headers).json()["email_verified"] is False

    def test_the_code_confirms_the_address(self, client, db_session, brevo):
        """TC-API-ACC-031 | AC-01.1 | T05 | positive | the emailed 6-digit code confirms the address; only its hash is stored and it is used up"""
        user = _no_phone(db_session, verified=False)
        headers = auth_headers(user)
        assert client.post("/api/auth/resend-verification", headers=headers).json() == {"sent": True, "verified": False}
        code = _code_from(brevo)
        stored = db_session.scalar(select(EmailCode))
        assert stored.purpose == "verify_email" and code not in stored.code_hash
        response = client.post("/api/auth/verify-email", json={"code": code}, headers=headers)
        assert response.status_code == 200 and response.json()["email_verified"] is True
        assert _count(db_session, EmailCode) == 0

    def test_wrong_codes_are_counted_and_the_code_burns(self, client, db_session, brevo):
        """TC-API-ACC-032 | AC-17.1 | T13 | negative | five wrong guesses burn the code, so even the right one no longer works"""
        user = _no_phone(db_session, verified=False)
        headers = auth_headers(user)
        client.post("/api/auth/resend-verification", headers=headers)
        code = _code_from(brevo)
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(email_codes.MAX_ATTEMPTS):
            assert client.post("/api/auth/verify-email", json={"code": wrong}, headers=headers).status_code == 422
        assert client.post("/api/auth/verify-email", json={"code": code}, headers=headers).status_code == 422
        assert client.get(ME, headers=headers).json()["email_verified"] is False

    def test_an_expired_code_is_refused(self, client, db_session, brevo):
        """TC-API-ACC-033 | AC-17.1 | T13 | boundary | a code past its lifetime is refused"""
        user = _no_phone(db_session, verified=False)
        headers = auth_headers(user)
        client.post("/api/auth/resend-verification", headers=headers)
        code = _code_from(brevo)
        db_session.scalar(select(EmailCode)).expires_at = datetime.utcnow() - timedelta(seconds=1)
        db_session.commit()
        assert client.post("/api/auth/verify-email", json={"code": code}, headers=headers).status_code == 422

    def test_a_second_code_within_a_minute_is_refused(self, client, db_session, brevo):
        """TC-API-ACC-034 | AC-17.1 | T13 | negative | asking again within a minute is 429 and sends nothing"""
        user = _no_phone(db_session, verified=False)
        headers = auth_headers(user)
        client.post("/api/auth/resend-verification", headers=headers)
        assert client.post("/api/auth/resend-verification", headers=headers).status_code == 429
        assert len(brevo.requests) == 1

    def test_a_failed_code_email_is_not_stored(self, client, db_session, brevo):
        """TC-API-ACC-035 | AC-10.4 | T13 | business | an email carrying a code is never written to failed_emails"""
        brevo.status = 500
        user = _no_phone(db_session, verified=False)
        with pytest.raises(Exception):
            client.post("/api/auth/resend-verification", headers=auth_headers(user))
        assert _count(db_session, FailedEmail) == 0

    def test_confirmed_accounts_are_not_sent_a_code(self, client, db_session, brevo):
        """TC-API-ACC-036 | AC-01.1 | T05 | boundary | an already confirmed account gets no code"""
        user = make_user(db_session)
        assert client.post("/api/auth/resend-verification", headers=auth_headers(user)).json() == {"sent": False, "verified": True}
        assert brevo.requests == []

    def test_the_requirement_can_be_switched_off(self, client, db_session, monkeypatch):
        """TC-API-ACC-037 | AC-01.1 | T01 | boundary | with REQUIRE_EMAIL_VERIFICATION off everyone counts as confirmed"""
        monkeypatch.setattr(settings, "require_email_verification", False)
        user = make_user(db_session)
        user.email_verified_at = None
        db_session.commit()
        assert client.get(ME, headers=auth_headers(user)).json()["email_verified"] is True
        assert client.post(NEEDS, json=need_payload(), headers=auth_headers(user)).status_code == 201

    @pytest.mark.parametrize("code", ["12345", "1234567", "abcdef", ""])
    def test_code_format(self, client, db_session, code):
        """TC-API-ACC-038 | AC-17.1 | T05 | boundary | a code is exactly six digits"""
        user = _no_phone(db_session, verified=False)
        assert client.post("/api/auth/verify-email", json={"code": code}, headers=auth_headers(user)).status_code == 422


class TestPasswordReset:
    FORGOT = "/api/auth/forgot-password"
    RESET = "/api/auth/reset-password"

    def test_the_answer_never_says_whether_the_address_exists(self, client, db_session, brevo):
        """TC-API-ACC-040 | AC-17.1 | T13 | business | a known and an unknown address get the same status and body; only the known one is emailed"""
        user = make_user(db_session)
        known = client.post(self.FORGOT, json={"email": user.email})
        unknown = client.post(self.FORGOT, json={"email": "nobody@gmail.com"})
        assert (known.status_code, known.json()) == (unknown.status_code, unknown.json()) == (
            200, {"message": "If that address has an account, a code is on its way."})
        assert [r["json"]["to"][0]["email"] for r in brevo.requests] == [user.email]

    def test_reset_changes_the_password_and_signs_out_old_sessions(self, client, db_session, brevo):
        """TC-API-ACC-041 | AC-02.1 | T04 | business | the code sets a new password, the old one stops working, and tokens issued earlier are refused"""
        user = make_user(db_session)
        user.pwd_changed_at = None
        old_token = {"Authorization": f"Bearer {create_access_token(user.id)}"}
        db_session.commit()
        client.post(self.FORGOT, json={"email": user.email})
        code = _code_from(brevo)

        # Make the reset land in a later second than the old token.
        import time
        time.sleep(1.1)
        response = client.post(self.RESET, json={"email": user.email, "code": code, "new_password": "NewPassw0rd"})
        assert response.status_code == 200
        db_session.refresh(user)
        assert verify_password("NewPassw0rd", user.password_hash)
        assert client.get(ME, headers=old_token).status_code == 401
        assert client.post("/api/auth/login", json={"email": user.email, "password": "Passw0rd1"}).status_code == 401
        token = client.post("/api/auth/login", json={"email": user.email, "password": "NewPassw0rd"}).json()["access_token"]
        assert client.get(ME, headers={"Authorization": f"Bearer {token}"}).status_code == 200

    def test_a_wrong_or_reused_code_is_refused(self, client, db_session, brevo):
        """TC-API-ACC-042 | AC-17.1 | T13 | negative | a wrong code changes nothing, and a code works only once"""
        user = make_user(db_session)
        client.post(self.FORGOT, json={"email": user.email})
        code = _code_from(brevo)
        wrong = "000000" if code != "000000" else "111111"
        body = {"email": user.email, "new_password": "NewPassw0rd"}
        assert client.post(self.RESET, json={**body, "code": wrong}).status_code == 422
        assert client.post(self.RESET, json={**body, "code": code}).status_code == 200
        assert client.post(self.RESET, json={**body, "code": code}).status_code == 422

    def test_unknown_address_and_weak_password(self, client, db_session):
        """TC-API-ACC-043 | AC-17.1 | T05 | negative | an unknown address answers like a wrong code; a weak password is a 422"""
        user = make_user(db_session)
        assert client.post(self.RESET, json={"email": "nobody@gmail.com", "code": "123456", "new_password": "NewPassw0rd"}).status_code == 422
        assert client.post(self.RESET, json={"email": user.email, "code": "123456", "new_password": "short"}).status_code == 422

    def test_a_google_only_account_gets_no_code(self, client, db_session, brevo):
        """TC-API-ACC-044 | AC-21.1 | T05 | business | an account with no password is told to use Google sign-in and receives no code"""
        user = make_user(db_session)
        user.password_hash = None
        db_session.commit()
        client.post(self.FORGOT, json={"email": user.email})
        (request,) = brevo.requests
        assert "Sign in with Google" in request["json"]["htmlContent"] and not re.search(r"\d{6}", request["json"]["htmlContent"])
        assert _count(db_session, EmailCode) == 0

    def test_reset_emails_per_address_are_limited(self, client, db_session):
        """TC-API-ACC-045 | AC-17.1 | T13 | negative | one address can be asked for only a few times an hour"""
        codes = [client.post(self.FORGOT, json={"email": "flood@gmail.com"}).status_code for _ in range(4)]
        assert codes == [200, 200, 200, 429]

    def test_a_reset_confirms_the_address(self, client, db_session, brevo):
        """TC-API-ACC-046 | AC-01.1 | T05 | business | the code reached the inbox, so a reset also confirms an unconfirmed address"""
        user = make_user(db_session)
        user.email_verified_at = None
        db_session.commit()
        client.post(self.FORGOT, json={"email": user.email})
        client.post(self.RESET, json={"email": user.email, "code": _code_from(brevo), "new_password": "NewPassw0rd"})
        db_session.refresh(user)
        assert user.email_verified_at is not None


class TestPasswordChange:
    def test_change_needs_the_current_password_and_keeps_this_session(self, client, db_session):
        """TC-API-ACC-050 | AC-02.1 | T04 | business | the current password is required; the answer carries a token that keeps working"""
        user = make_user(db_session)
        headers = auth_headers(user)
        wrong = client.post(PASSWORD, json={"current_password": "nope", "new_password": "NewPassw0rd"}, headers=headers)
        assert wrong.status_code == 422 and wrong.json()["detail"].startswith("current_password:")
        missing = client.post(PASSWORD, json={"new_password": "NewPassw0rd"}, headers=headers)
        assert missing.status_code == 422
        done = client.post(PASSWORD, json={"current_password": "Passw0rd1", "new_password": "NewPassw0rd"}, headers=headers)
        assert done.status_code == 200
        assert client.get(ME, headers={"Authorization": f"Bearer {done.json()['access_token']}"}).status_code == 200

    def test_a_google_account_can_add_a_first_password(self, client, db_session):
        """TC-API-ACC-051 | AC-21.1 | T04 | positive | an account without a password sets one without a current password and can then log in with it"""
        user = make_user(db_session)
        user.password_hash = None
        db_session.commit()
        assert client.get(ME, headers=auth_headers(user)).json()["has_password"] is False
        assert client.post(PASSWORD, json={"new_password": "NewPassw0rd"}, headers=auth_headers(user)).status_code == 200
        assert client.post("/api/auth/login", json={"email": user.email, "password": "NewPassw0rd"}).status_code == 200

    def test_weak_new_password(self, client, db_session):
        """TC-API-ACC-052 | AC-01.5 | T04 | negative | the new password follows the sign-up rules"""
        user = make_user(db_session)
        body = {"current_password": "Passw0rd1", "new_password": "allletters"}
        assert client.post(PASSWORD, json=body, headers=auth_headers(user)).status_code == 422

    def test_tokens_from_before_the_change_stop_working(self, client, db_session):
        """TC-API-ACC-053 | AC-03.2 | T06 | business | a token with no issue time, or one issued before the change, is refused once the password has changed"""
        import jwt

        user = make_user(db_session)
        user.pwd_changed_at = datetime.utcnow() + timedelta(seconds=5)
        db_session.commit()
        assert client.get(ME, headers=auth_headers(user)).status_code == 401
        legacy = jwt.encode({"sub": str(user.id), "exp": datetime.utcnow() + timedelta(hours=1)}, settings.secret_key, algorithm=settings.algorithm)
        assert client.get(ME, headers={"Authorization": f"Bearer {legacy}"}).status_code == 401

    def test_tokens_without_issue_time_work_until_a_password_change(self, client, db_session):
        """TC-API-ACC-054 | AC-03.2 | T06 | boundary | sessions from before this release keep working for members who never changed their password"""
        import jwt

        user = make_user(db_session)
        legacy = jwt.encode({"sub": str(user.id), "exp": datetime.utcnow() + timedelta(hours=1)}, settings.secret_key, algorithm=settings.algorithm)
        assert client.get(ME, headers={"Authorization": f"Bearer {legacy}"}).status_code == 200


class TestLastSeen:
    def test_updated_at_most_once_an_hour(self, client, db_session):
        """TC-API-ACC-060 | AC-13.1 | T12 | business | using the site records when the member was last seen, at most once an hour"""
        user = make_user(db_session)
        headers = auth_headers(user)
        client.get(ME, headers=headers)
        db_session.refresh(user)
        first = user.last_seen_at
        assert first is not None
        client.get(ME, headers=headers)
        db_session.refresh(user)
        assert user.last_seen_at == first
        user.last_seen_at = first - timedelta(hours=2)
        db_session.commit()
        client.get(ME, headers=headers)
        db_session.refresh(user)
        assert user.last_seen_at > first - timedelta(minutes=1)


class TestProfileWithoutGate:
    def test_role_and_joining_date_are_optional(self, client, db_session, monkeypatch):
        """TC-API-ACC-070 | AC-22.2 | T08 | business | an account with no role or joining date can post, and its listing shows no role"""
        install_fake_cloudinary(monkeypatch)
        user = make_user(db_session)
        user.role = None
        user.joining_date = None
        db_session.commit()
        created = client.post(LISTINGS, data=listing_form(), headers=auth_headers(user))
        assert created.status_code == 201 and created.json()["owner_role"] is None
        assert client.get(LISTINGS).json()[0]["owner_role"] is None
        assert client.get(ME, headers=auth_headers(user)).json()["profile_complete"] is False

    def test_digest_switch(self, client, db_session):
        """TC-API-ACC-071 | AC-22.5 | T05 | positive | the daily email can be switched off and on from the profile, on its own"""
        user = make_user(db_session)
        headers = auth_headers(user)
        assert client.get(ME, headers=headers).json()["digest_opt_in"] is True
        assert client.patch(ME, json={"digest_opt_in": False}, headers=headers).json()["digest_opt_in"] is False
        assert client.patch(ME, json={"digest_opt_in": True}, headers=headers).json()["digest_opt_in"] is True


class TestAvatar:
    @pytest.fixture
    def uploads(self, monkeypatch):
        calls = []

        async def fake_upload(file, user_id):
            calls.append(user_id)
            return {"public_id": f"avatars/{user_id}/{len(calls)}", "url": f"https://res.cloudinary.com/test/avatar-{len(calls)}.webp"}

        monkeypatch.setattr("app.routers.users.upload_avatar", fake_upload)
        return calls

    def test_upload_replace_and_remove(self, client, db_session, uploads, no_cloudinary_on_admin_delete):
        """TC-API-ACC-080 | AC-22.5 | T09 | positive | a photo can be added, replaced (the old file is deleted) and removed"""
        user = make_user(db_session)
        headers = auth_headers(user)
        first = client.post(AVATAR, files=[("image", ("me.png", b"x", "image/png"))], headers=headers)
        assert first.status_code == 200 and first.json()["avatar_url"].endswith("avatar-1.webp")
        second = client.post(AVATAR, files=[("image", ("me.png", b"x", "image/png"))], headers=headers)
        assert second.json()["avatar_url"].endswith("avatar-2.webp")
        assert no_cloudinary_on_admin_delete == [f"avatars/{user.id}/1"]
        removed = client.delete(AVATAR, headers=headers)
        assert removed.json()["avatar_url"] is None
        assert no_cloudinary_on_admin_delete == [f"avatars/{user.id}/1", f"avatars/{user.id}/2"]

    def test_the_photo_shows_where_the_name_does(self, client, db_session, uploads):
        """TC-API-ACC-081 | AC-10.4 | T13 | business | the photo is in listing and need payloads next to the name; no contact details are added"""
        user = make_user(db_session)
        client.post(AVATAR, files=[("image", ("me.png", b"x", "image/png"))], headers=auth_headers(user))
        add_listing(db_session, user)
        item = client.get(LISTINGS).json()[0]
        assert item["owner_avatar_url"].endswith("avatar-1.webp")
        assert "email" not in str(item) and user.phone not in str(item)

    def test_a_real_wrong_file_is_refused(self, client, db_session):
        """TC-API-ACC-082 | AC-08.2 | T09 | negative | the same type and content checks as listing photos apply: a text file is refused"""
        user = make_user(db_session)
        response = client.post(AVATAR, files=[("image", ("notes.txt", b"hello", "text/plain"))], headers=auth_headers(user))
        assert response.status_code == 400
        fake_png = client.post(AVATAR, files=[("image", ("x.png", b"not really a png", "image/png"))], headers=auth_headers(user))
        assert fake_png.status_code == 400

    def test_needs_login(self, client):
        """TC-API-ACC-083 | AC-03.2 | T06 | negative | photos are for the logged-in member only"""
        assert client.post(AVATAR, files=[image_part()]).status_code in (401, 403)
        assert client.delete(AVATAR).status_code in (401, 403)


class TestDeactivationRemovesThePhoto:
    def test_photo_file_and_link_are_cleared(self, client, db_session, no_cloudinary_on_admin_delete):
        """TC-API-ACC-090 | AC-12.5 | T09 | business | deactivating a member removes their profile photo from Cloudinary and clears the link; reactivating does not bring it back"""
        admin = make_user(db_session, is_admin=True)
        member = make_user(db_session)
        member.avatar_url = "https://res.cloudinary.com/test/a.webp"
        member.avatar_public_id = "avatars/9/1"
        db_session.commit()
        url = f"/api/admin/users/{member.id}"
        assert client.patch(url, json={"is_active": False}, headers=auth_headers(admin)).status_code == 200
        db_session.refresh(member)
        assert (member.avatar_url, member.avatar_public_id) == (None, None)
        assert no_cloudinary_on_admin_delete == ["avatars/9/1"]
        assert client.patch(url, json={"is_active": True}, headers=auth_headers(admin)).status_code == 200
        assert no_cloudinary_on_admin_delete == ["avatars/9/1"]

    def test_a_cloudinary_failure_does_not_block_deactivation(self, client, db_session, monkeypatch):
        """TC-API-ACC-091 | AC-12.5 | T09 | negative | if Cloudinary fails the member is still deactivated"""
        def boom(public_id):
            raise RuntimeError("down")

        monkeypatch.setattr("app.routers.admin.delete_image", boom)
        admin, member = make_user(db_session, is_admin=True), make_user(db_session)
        member.avatar_url, member.avatar_public_id = "https://x/a.webp", "avatars/9/2"
        db_session.commit()
        assert client.patch(f"/api/admin/users/{member.id}", json={"is_active": False}, headers=auth_headers(admin)).status_code == 200
        db_session.refresh(member)
        assert member.is_active is False and member.avatar_url is None
