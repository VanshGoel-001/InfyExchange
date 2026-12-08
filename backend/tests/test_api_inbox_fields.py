"""API tests: what the inbox shows about the other side, and contact details after a block."""

from app.models import UserBlock
from app.utils.enums import InterestStatus
from tests.conftest import auth_headers, make_user
from tests.support import add_interest, add_listing


def _scene(db):
    owner, buyer = make_user(db), make_user(db)
    listing = add_listing(db, owner, title="Spare kettle", price=300)
    return owner, buyer, listing


class TestInboxFields:
    def test_a_sent_enquiry_names_the_listing_owner_and_price(self, client, db_session):
        """TC-API-INB-001 | AC-09.1 | T10 | positive | the sender sees the owner's name and the price, and no contact details"""
        owner, buyer, listing = _scene(db_session)
        add_interest(db_session, listing, buyer, status=InterestStatus.PENDING)
        item = client.get("/api/interests/sent", headers=auth_headers(buyer)).json()[0]
        assert (item["listing_owner_name"], item["listing_price"]) == (owner.name, 300)
        assert owner.email not in str(item) and owner.phone not in str(item)


class TestContactAfterBlock:
    def test_a_block_in_either_direction_takes_contact_details_away(self, client, db_session):
        """TC-API-INB-002 | AC-10.4 | T08 | negative | after a block neither side can read the other's contact details; unblocking restores them"""
        owner, buyer, listing = _scene(db_session)
        interest = add_interest(db_session, listing, buyer, status=InterestStatus.ACCEPTED)
        url = f"/api/interests/{interest.id}/contact"
        assert client.get(url, headers=auth_headers(buyer)).status_code == 200

        for blocker, blocked in ((owner, buyer), (buyer, owner)):
            block = UserBlock(blocker_id=blocker.id, blocked_id=blocked.id)
            db_session.add(block)
            db_session.commit()
            for viewer in (owner, buyer):
                response = client.get(url, headers=auth_headers(viewer))
                assert response.status_code == 403
                assert owner.phone not in response.text and buyer.phone not in response.text
            db_session.delete(block)
            db_session.commit()

        assert client.get(url, headers=auth_headers(owner)).status_code == 200

    def test_a_stranger_still_gets_the_usual_refusal(self, client, db_session):
        """TC-API-INB-003 | AC-10.4 | T08 | negative | someone outside the enquiry is refused as before, whether or not a block exists"""
        owner, buyer, listing = _scene(db_session)
        interest = add_interest(db_session, listing, buyer, status=InterestStatus.ACCEPTED)
        response = client.get(f"/api/interests/{interest.id}/contact", headers=auth_headers(make_user(db_session)))
        assert response.status_code == 403
        assert "not part of this connection" in response.json()["detail"]
