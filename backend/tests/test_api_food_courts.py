"""API tests: food courts, the admin-editable list Night Cravings shows."""

import pytest
from sqlalchemy import select

from app.models import AuditLog
from tests.conftest import auth_headers, make_user

PUBLIC = "/api/food-courts"
ADMIN = "/api/admin/food-courts"
COURT = {"name": "Enroute FC8", "location": "Near the parking", "walk_minutes": 9, "hours": {"monday": "07:00-10:30, 19:00-21:00", "sunday": ""}}


@pytest.fixture
def headers(db_session):
    return auth_headers(make_user(db_session, is_admin=True))


class TestFoodCourts:
    def test_an_admin_adds_a_court_and_everyone_can_see_it(self, client, db_session, headers):
        """TC-API-FDC-001 | AC-12.1 | T12 | positive | created by an admin, listed publicly without a login with its hours per day, and written to the audit log"""
        assert client.post(ADMIN, json=COURT, headers=headers).status_code == 201
        listed = client.get(PUBLIC).json()
        assert listed[0]["name"] == "Enroute FC8" and listed[0]["walk_minutes"] == 9
        assert listed[0]["hours"] == {"monday": "07:00-10:30, 19:00-21:00", "sunday": ""}
        assert "is_active" not in listed[0]
        assert db_session.scalar(select(AuditLog).where(AuditLog.action == "CREATE_FOOD_COURT")) is not None

    def test_members_and_visitors_cannot_change_the_list(self, client, db_session):
        """TC-API-FDC-002 | AC-12.2 | T12 | negative | a member gets 403 and a visitor 401 or 403; nothing is created"""
        member = make_user(db_session)
        assert client.post(ADMIN, json=COURT, headers=auth_headers(member)).status_code == 403
        assert client.post(ADMIN, json=COURT).status_code in (401, 403)
        assert client.get(PUBLIC).json() == []

    def test_a_hidden_court_leaves_the_public_list(self, client, headers):
        """TC-API-FDC-003 | AC-12.1 | T12 | business | switching a court off hides it from members but keeps it for admins; walk time can be cleared"""
        court = client.post(ADMIN, json=COURT, headers=headers).json()
        updated = client.patch(f"{ADMIN}/{court['id']}", json={"is_active": False, "walk_minutes": None}, headers=headers)
        assert updated.status_code == 200 and updated.json()["walk_minutes"] is None
        assert client.get(PUBLIC).json() == []
        assert len(client.get(ADMIN, headers=headers).json()) == 1

    @pytest.mark.parametrize(
        "bad",
        [
            {"hours": {"monday": "7am-9am"}},
            {"hours": {"monday": "24:00-02:00"}},
            {"hours": {"monday": "09:00-09:00"}},
            {"hours": {"funday": "07:00-08:00"}},
            {"hours": {"monday": "01:00-02:00, 03:00-04:00, 05:00-06:00, 07:00-08:00, 09:00-10:00"}},
            {"walk_minutes": 0},
            {"walk_minutes": 121},
            {"name": " "},
            {"colour": "red"},
        ],
    )
    def test_bad_input_is_refused(self, client, headers, bad):
        """TC-API-FDC-004 | AC-12.1 | T12 | boundary | opening times are HH:MM-HH:MM for real days, walk 1 to 120, unknown fields refused"""
        assert client.post(ADMIN, json={**COURT, **bad}, headers=headers).status_code == 422

    def test_overnight_and_all_day_times_are_accepted(self, client, headers):
        """TC-API-FDC-005 | AC-12.1 | T12 | boundary | a window may end at 24:00 or run past midnight; spaces are tidied"""
        body = {**COURT, "hours": {"friday": "00:00-24:00", "saturday": "19:00 - 01:30"}}
        assert client.post(ADMIN, json=body, headers=headers).json()["hours"]["saturday"] == "19:00-01:30"

    def test_names_are_unique_ignoring_case(self, client, headers):
        """TC-API-FDC-006 | AC-12.1 | T12 | negative | a second court with the same name is a 409; a missing one is a 404"""
        assert client.post(ADMIN, json=COURT, headers=headers).status_code == 201
        assert client.post(ADMIN, json={**COURT, "name": "enroute fc8"}, headers=headers).status_code == 409
        assert client.patch(f"{ADMIN}/999999", json={"is_active": False}, headers=headers).status_code == 404
