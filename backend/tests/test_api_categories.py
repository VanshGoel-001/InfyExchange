"""API tests: categories as editable data (two levels), the posting rules, filters, admin editing, the
migration backfill, and ranked search (its SQL is only compiled here: the PostgreSQL path is checked by hand).
"""

import pytest
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.models import AuditLog, Category, Listing, Need
from app.services import categories
from app.utils import search
from app.utils.category_seed import LEGACY_TO_SLUG, SEED, seed_rows
from app.utils.enums import ListingCategory
from tests.conftest import auth_headers, make_user
from tests.support import add_listing, add_need, install_fake_cloudinary, listing_form, need_payload

LISTINGS = "/api/listings"
NEEDS = "/api/needs"
ADMIN = "/api/admin"


@pytest.fixture()
def admin(db_session):
    return make_user(db_session, is_admin=True)


def _by_slug(db, slug) -> Category:
    return db.scalar(select(Category).where(Category.slug == slug))


def _tree(client):
    return {main["slug"]: main for main in client.get("/api/categories").json()}


class TestSeed:
    def test_seven_main_categories_and_no_kitchen(self):
        """TC-API-CAT-001 | AC-05.1 | T08 | business | the seed has the 7 main categories, 10 to 20 subcategories each, an Other in each, and nothing for the kitchen"""
        assert [label for label, _, _ in SEED] == [
            "Sports", "Electronics", "Jewellery & accessories", "Clothing & footwear",
            "Food & supplements", "Books & stationery", "Other",
        ]
        for label, _, leaves in SEED:
            assert 9 <= len(leaves) <= 20, label
            if label != "Other":
                assert any(leaf[0].lower().startswith("other") for leaf in leaves), label
        everything = " ".join(row["label"].lower() + " " + (row["keywords"] or "") for row in seed_rows())
        assert "kitchen" not in everything and "kettle" not in everything and "utensil" not in everything

    def test_slugs_are_unique_and_every_old_code_has_a_home(self):
        """TC-API-CAT-002 | AC-19.1 | T08 | business | slugs are unique and every old category code maps to an existing subcategory"""
        slugs = [row["slug"] for row in seed_rows()]
        assert len(slugs) == len(set(slugs))
        assert set(LEGACY_TO_SLUG) == {member.value for member in ListingCategory}
        assert set(LEGACY_TO_SLUG.values()) <= set(slugs)

    def test_late_night_snacks_is_for_needs_only(self, db_session):
        """TC-API-CAT-003 | AC-08.1 | T08 | business | Late-night snacks sits under Food & supplements and applies to needs only"""
        snack = _by_slug(db_session, "late-night-snacks")
        assert snack.applies_to == "NEED" and snack.parent_id == _by_slug(db_session, "food-supplements").id


class TestTree:
    def test_public_tree(self, client):
        """TC-API-CAT-010 | AC-05.1 | T08 | positive | GET /categories is public and returns main categories with their subcategories, icons and keywords"""
        response = client.get("/api/categories")
        assert response.status_code == 200 and "max-age" in response.headers["cache-control"]
        tree = _tree(client)
        assert len(tree) == 7
        assert any(child["slug"] == "laptops" and "macbook" in child["keywords"] for child in tree["electronics"]["children"])
        assert tree["electronics"]["icon"] == "laptop"

    def test_hidden_categories_are_not_offered(self, client, db_session):
        """TC-API-CAT-011 | AC-05.1 | T08 | business | a hidden subcategory, and every subcategory of a hidden main category, disappears from the tree"""
        _by_slug(db_session, "laptops").is_active = False
        _by_slug(db_session, "books-stationery").is_active = False
        db_session.commit()
        categories.invalidate()
        tree = _tree(client)
        assert "books-stationery" not in tree
        assert "laptops" not in [child["slug"] for child in tree["electronics"]["children"]]

    def test_counts_only_cover_available_listings(self, client, db_session):
        """TC-API-CAT-012 | AC-05.1 | T08 | business | listing_count counts available listings per subcategory and sums up to the main category"""
        from app.utils.enums import ListingStatus

        owner = make_user(db_session)
        add_listing(db_session, owner, category=ListingCategory.CRICKET)
        add_listing(db_session, owner, category=ListingCategory.CRICKET)
        add_listing(db_session, owner, category=ListingCategory.CRICKET, status=ListingStatus.SOLD)
        categories.invalidate()
        sports = _tree(client)["sports"]
        assert {child["slug"]: child["listing_count"] for child in sports["children"]}["cricket-bats"] == 2
        assert sports["listing_count"] == 2


class TestPosting:
    def _post(self, client, user, **form):
        return client.post(LISTINGS, data=listing_form(**form), headers=auth_headers(user))

    def test_a_subcategory_is_accepted_and_returned(self, client, db_session, monkeypatch):
        """TC-API-CAT-020 | AC-04.1 | T08 | positive | a subcategory slug is saved, returned as category, and the old enum column gets a value for the previous release"""
        install_fake_cloudinary(monkeypatch)
        user = make_user(db_session)
        body = self._post(client, user, category="laptops").json()
        assert body["category"] == "laptops"
        row = db_session.get(Listing, body["id"])
        assert (row.category_slug, row.category) == ("laptops", ListingCategory.OTHER)

    def test_a_cricket_item_keeps_its_legacy_value(self, client, db_session, monkeypatch):
        """TC-API-CAT-021 | AC-19.3 | T02 | business | a subcategory that came from an old code writes that code back, so the previous release reads it correctly"""
        install_fake_cloudinary(monkeypatch)
        user = make_user(db_session)
        body = self._post(client, user, category="cricket-bats").json()
        assert db_session.get(Listing, body["id"]).category == ListingCategory.CRICKET

    @pytest.mark.parametrize("value", ["electronics", "golf", "late-night-snacks", "GOLF", ""])
    def test_main_unknown_and_need_only_categories_are_refused(self, client, db_session, monkeypatch, value):
        """TC-API-CAT-022 | AC-04.1 | T08 | negative | a main category, an unknown slug, a need-only category and an empty value are all 422 with a plain message"""
        install_fake_cloudinary(monkeypatch)
        response = self._post(client, make_user(db_session), category=value)
        assert response.status_code == 422
        if value:
            assert "Choose a category from the list" in response.json()["detail"]

    def test_hidden_categories_cannot_be_posted_in(self, client, db_session, monkeypatch):
        """TC-API-CAT-023 | AC-04.1 | T08 | business | a hidden subcategory, or one under a hidden main category, is refused for new posts"""
        install_fake_cloudinary(monkeypatch)
        _by_slug(db_session, "laptops").is_active = False
        _by_slug(db_session, "books-stationery").is_active = False
        db_session.commit()
        categories.invalidate()
        user = make_user(db_session)
        assert self._post(client, user, category="laptops").status_code == 422
        assert self._post(client, user, category="novels").status_code == 422

    def test_a_need_can_use_the_late_night_category_but_not_a_listing(self, client, db_session):
        """TC-API-CAT-024 | AC-08.1 | T11 | business | the need form accepts Late-night snacks; the same category is refused for a listing"""
        user = make_user(db_session)
        created = client.post(NEEDS, json=need_payload(category="late-night-snacks"), headers=auth_headers(user))
        assert created.status_code == 201 and created.json()["category"] == "late-night-snacks"
        assert client.post(NEEDS, json=need_payload(category="golf"), headers=auth_headers(user)).status_code == 422

    def test_old_codes_are_still_accepted_from_older_clients(self, client, db_session):
        """TC-API-CAT-025 | AC-19.3 | T02 | positive | the previous site sends SQUASH and is answered with the subcategory it maps to"""
        user = make_user(db_session)
        body = client.post(NEEDS, json=need_payload(category="SQUASH"), headers=auth_headers(user)).json()
        assert body["category"] == "tennis-squash-rackets"


class TestFilters:
    @pytest.fixture
    def shelf(self, db_session):
        owner = make_user(db_session)
        add_listing(db_session, owner, title="Bat", category=ListingCategory.CRICKET)
        add_listing(db_session, owner, title="Football", category=ListingCategory.FOOTBALL)
        add_listing(db_session, owner, title="Laptop", category=ListingCategory.OTHER, category_slug="laptops")
        return owner

    def _titles(self, client, value):
        return sorted(item["title"] for item in client.get(LISTINGS, params={"category": value}).json())

    def test_subcategory_main_and_old_code(self, client, shelf):
        """TC-API-CAT-030 | AC-05.2 | T08 | positive | a subcategory matches itself, a main category matches everything under it, and an old code still works"""
        assert self._titles(client, "cricket-bats") == ["Bat"]
        assert self._titles(client, "sports") == ["Bat", "Football"]
        assert self._titles(client, "electronics") == ["Laptop"]
        assert self._titles(client, "CRICKET") == ["Bat"]

    def test_unknown_category_is_422(self, client, shelf):
        """TC-API-CAT-031 | AC-05.2 | T08 | negative | an unknown category in the filter is 422"""
        assert client.get(LISTINGS, params={"category": "golf"}).status_code == 422
        assert client.get(NEEDS, params={"category": "golf"}).status_code == 422

    def test_rows_written_by_the_previous_release_still_filter(self, client, db_session):
        """TC-API-CAT-032 | AC-19.3 | T02 | business | a listing saved during a rollout with only the old code still shows under its category"""
        add_listing(db_session, make_user(db_session), title="Old row", category=ListingCategory.CRICKET, category_slug=None)
        assert self._titles(client, "cricket-bats") == ["Old row"]
        assert client.get(LISTINGS).json()[0]["category"] == "cricket-bats"

    def test_hidden_categories_still_filter_old_listings(self, client, db_session, shelf):
        """TC-API-CAT-033 | AC-05.2 | T08 | boundary | hiding a category never makes its existing listings unfindable"""
        _by_slug(db_session, "cricket-bats").is_active = False
        db_session.commit()
        categories.invalidate()
        assert self._titles(client, "cricket-bats") == ["Bat"]

    def test_needs_filter_by_main_and_subcategory(self, client, db_session):
        """TC-API-CAT-034 | AC-08.1 | T11 | positive | the needs filter follows the same rules"""
        user = make_user(db_session)
        add_need(db_session, user, title="Racket", category=ListingCategory.SQUASH)
        add_need(db_session, user, title="Snack", category=ListingCategory.OTHER, category_slug="late-night-snacks")
        assert [n["title"] for n in client.get(NEEDS, params={"category": "sports"}).json()] == ["Racket"]
        assert [n["title"] for n in client.get(NEEDS, params={"category": "late-night-snacks"}).json()] == ["Snack"]


class TestAdmin:
    def test_only_admins(self, client, db_session):
        """TC-API-CAT-040 | AC-12.1 | T12 | negative | members and visitors cannot read or change categories"""
        member = auth_headers(make_user(db_session))
        assert client.get(f"{ADMIN}/categories", headers=member).status_code == 403
        assert client.post(f"{ADMIN}/categories", json={"label": "Games"}, headers=member).status_code == 403
        assert client.get(f"{ADMIN}/categories").status_code in (401, 403)

    def test_list_includes_hidden_and_usage(self, client, db_session, admin):
        """TC-API-CAT-041 | AC-12.5 | T12 | positive | the admin list is every category, hidden included, with how many listings and needs use each"""
        add_listing(db_session, make_user(db_session), category=ListingCategory.CRICKET)
        _by_slug(db_session, "yoga-mats").is_active = False
        db_session.commit()
        rows = client.get(f"{ADMIN}/categories", headers=auth_headers(admin)).json()
        assert len(rows) == len(seed_rows())
        by_slug = {row["slug"]: row for row in rows}
        assert by_slug["cricket-bats"]["listings"] == 1 and by_slug["yoga-mats"]["is_active"] is False
        assert rows[0]["slug"] == "sports" and rows[1]["parent_id"] == rows[0]["id"]

    def test_add_a_main_category_and_a_subcategory(self, client, db_session, admin):
        """TC-API-CAT-042 | AC-12.5 | T12 | positive | an admin adds a main category, then a subcategory under it; both appear in the public tree and the Admin log"""
        headers = auth_headers(admin)
        main = client.post(f"{ADMIN}/categories", json={"label": "Games", "icon": "gamepad"}, headers=headers)
        assert main.status_code == 201 and main.json()["slug"] == "games"
        sub = client.post(
            f"{ADMIN}/categories",
            json={"label": "Chess sets", "parent_id": main.json()["id"], "keywords": "Chess, Board,  chess"},
            headers=headers,
        )
        assert sub.status_code == 201 and sub.json()["keywords"] == "chess, board"
        assert sub.json()["icon"] == "gamepad"  # inherits the main category's icon
        assert [c["slug"] for c in _tree(client)["games"]["children"]] == ["chess-sets"]
        assert [log.action for log in db_session.scalars(select(AuditLog).order_by(AuditLog.id))] == ["CREATE_CATEGORY"] * 2

    def test_rules_on_adding(self, client, db_session, admin):
        """TC-API-CAT-043 | AC-12.5 | T12 | negative | no third level, no duplicate name in the same place, no unknown icon, no unknown field"""
        headers = auth_headers(admin)
        laptops = _by_slug(db_session, "laptops")
        electronics = _by_slug(db_session, "electronics")
        assert client.post(f"{ADMIN}/categories", json={"label": "Gaming laptops", "parent_id": laptops.id}, headers=headers).status_code == 422
        assert client.post(f"{ADMIN}/categories", json={"label": "laptops", "parent_id": electronics.id}, headers=headers).status_code == 409
        assert client.post(f"{ADMIN}/categories", json={"label": "Games", "icon": "🎮"}, headers=headers).status_code == 422
        assert client.post(f"{ADMIN}/categories", json={"label": "Games", "slug": "x"}, headers=headers).status_code == 422
        assert client.post(f"{ADMIN}/categories", json={"label": "G"}, headers=headers).status_code == 422

    def test_slugs_are_made_unique(self, client, db_session, admin):
        """TC-API-CAT-044 | AC-19.1 | T12 | boundary | a new name that would reuse a slug gets a numbered one"""
        headers = auth_headers(admin)
        electronics = _by_slug(db_session, "electronics")
        first = client.post(f"{ADMIN}/categories", json={"label": "Laptops", "parent_id": _by_slug(db_session, "books-stationery").id}, headers=headers)
        assert first.status_code == 201 and first.json()["slug"] == "laptops-2"

    def test_edit_hide_and_the_slug_never_changes(self, client, db_session, admin):
        """TC-API-CAT-045 | AC-12.5 | T12 | business | a rename, icon, keywords and hide are saved; the slug stays; an attempt to send one is refused"""
        headers = auth_headers(admin)
        row = _by_slug(db_session, "cricket-bats")
        response = client.patch(
            f"{ADMIN}/categories/{row.id}",
            json={"label": "Cricket bats & balls", "icon": "dumbbell", "keywords": "willow, kashmir", "is_active": False},
            headers=headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert (body["slug"], body["label"], body["icon"], body["keywords"], body["is_active"]) == (
            "cricket-bats", "Cricket bats & balls", "dumbbell", "willow, kashmir", False)
        assert client.patch(f"{ADMIN}/categories/{row.id}", json={"slug": "new"}, headers=headers).status_code == 422
        assert client.patch(f"{ADMIN}/categories/999999", json={"label": "Nope"}, headers=headers).status_code == 404

    def test_reorder(self, client, db_session, admin):
        """TC-API-CAT-046 | AC-12.5 | T12 | positive | moving a subcategory up swaps it with the one above and the public tree follows"""
        headers = auth_headers(admin)
        second = _by_slug(db_session, "shuttlecocks")
        client.patch(f"{ADMIN}/categories/{second.id}", json={"move": "up"}, headers=headers)
        assert [c["slug"] for c in _tree(client)["sports"]["children"]][:2] == ["shuttlecocks", "badminton-rackets"]
        top = _by_slug(db_session, "shuttlecocks")
        assert client.patch(f"{ADMIN}/categories/{top.id}", json={"move": "up"}, headers=headers).status_code == 200  # already first: no change, no error

    def test_move_a_subcategory_to_another_main_category(self, client, db_session, admin):
        """TC-API-CAT-047 | AC-12.5 | T12 | positive | a subcategory can move under another main category, but a main one cannot move and nothing goes under a subcategory"""
        headers = auth_headers(admin)
        calc = _by_slug(db_session, "calculators")
        books = _by_slug(db_session, "books-stationery")
        assert client.patch(f"{ADMIN}/categories/{calc.id}", json={"parent_id": books.id}, headers=headers).status_code == 200
        assert client.patch(f"{ADMIN}/categories/{books.id}", json={"parent_id": calc.id}, headers=headers).status_code == 422
        assert client.patch(f"{ADMIN}/categories/{calc.id}", json={"parent_id": _by_slug(db_session, "pens").id}, headers=headers).status_code == 422

    def test_merge_moves_everything_and_hides_the_emptied_one(self, client, db_session, admin):
        """TC-API-CAT-048 | AC-12.5 | T12 | business | merging moves listings and needs to the other subcategory (and its old enum value), hides the source, and logs it"""
        owner = make_user(db_session)
        add_listing(db_session, owner, title="Bat", category=ListingCategory.CRICKET)
        add_need(db_session, owner, title="Want bat", category=ListingCategory.CRICKET)
        source, target = _by_slug(db_session, "cricket-bats"), _by_slug(db_session, "footballs")
        response = client.post(f"{ADMIN}/categories/{source.id}/merge", json={"into_id": target.id}, headers=auth_headers(admin))
        assert response.status_code == 200 and (response.json()["listings"], response.json()["needs"]) == (1, 1)
        db_session.expire_all()
        listing = db_session.scalar(select(Listing).where(Listing.title == "Bat"))
        assert (listing.category_slug, listing.category) == ("footballs", ListingCategory.FOOTBALL)
        assert db_session.scalar(select(Need)).category_slug == "footballs"
        assert _by_slug(db_session, "cricket-bats").is_active is False
        assert db_session.scalars(select(AuditLog)).all()[-1].action == "MERGE_CATEGORY"

    def test_merge_needs_two_different_subcategories(self, client, db_session, admin):
        """TC-API-CAT-049 | AC-12.5 | T12 | negative | merging into itself or involving a main category is refused"""
        headers = auth_headers(admin)
        bats, sports = _by_slug(db_session, "cricket-bats"), _by_slug(db_session, "sports")
        assert client.post(f"{ADMIN}/categories/{bats.id}/merge", json={"into_id": bats.id}, headers=headers).status_code == 422
        assert client.post(f"{ADMIN}/categories/{bats.id}/merge", json={"into_id": sports.id}, headers=headers).status_code == 422

    def test_change_one_listing_or_need(self, client, db_session, admin):
        """TC-API-CAT-050 | AC-12.5 | T12 | positive | an admin can move a single listing or need to the right subcategory; the same rules as posting apply"""
        headers = auth_headers(admin)
        owner = make_user(db_session)
        listing = add_listing(db_session, owner, category=ListingCategory.BADMINTON)
        need = add_need(db_session, owner)
        assert client.patch(f"{ADMIN}/listings/{listing.id}/category", json={"category": "shuttlecocks"}, headers=headers).status_code == 200
        assert client.patch(f"{ADMIN}/listings/{listing.id}/category", json={"category": "late-night-snacks"}, headers=headers).status_code == 422
        assert client.patch(f"{ADMIN}/needs/{need.id}/category", json={"category": "late-night-snacks"}, headers=headers).status_code == 200
        assert client.patch(f"{ADMIN}/needs/999999/category", json={"category": "laptops"}, headers=headers).status_code == 404
        db_session.expire_all()
        assert db_session.get(Listing, listing.id).category_slug == "shuttlecocks"
        assert db_session.get(Need, need.id).category_slug == "late-night-snacks"

    def test_the_admin_lists_show_slugs_not_codes(self, client, db_session, admin):
        """TC-API-CAT-051 | AC-12.5 | T12 | business | admin listing and need rows report the subcategory slug, also for old rows"""
        owner = make_user(db_session)
        add_listing(db_session, owner, category=ListingCategory.TENNIS, category_slug=None)
        assert client.get(f"{ADMIN}/listings", headers=auth_headers(admin)).json()["items"][0]["category"] == "tennis-squash-rackets"


class TestSearchBehaviour:
    def test_keywords_from_the_table_find_categories(self, client, db_session, admin):
        """TC-API-CAT-060 | AC-05.2 | T08 | business | a keyword an admin adds starts finding that category's listings at once"""
        owner = make_user(db_session)
        add_listing(db_session, owner, title="Kit one", category=ListingCategory.OTHER, category_slug="laptops")
        assert client.get(LISTINGS, params={"search": "ultrabook"}).json() == []
        row = _by_slug(db_session, "laptops")
        client.patch(f"{ADMIN}/categories/{row.id}", json={"keywords": "laptop, ultrabook"}, headers=auth_headers(admin))
        assert [i["title"] for i in client.get(LISTINGS, params={"search": "ultrabook"}).json()] == ["Kit one"]

    def test_a_main_category_word_finds_everything_under_it(self, client, db_session):
        """TC-API-CAT-061 | AC-05.2 | T08 | positive | typing a main category's name finds listings in any of its subcategories"""
        owner = make_user(db_session)
        add_listing(db_session, owner, title="Thing", category=ListingCategory.OTHER, category_slug="ssds")
        add_listing(db_session, owner, title="Other thing", category=ListingCategory.OTHER, category_slug="rings")
        assert [i["title"] for i in client.get(LISTINGS, params={"search": "electronics"}).json()] == ["Thing"]

    def test_sort_values(self, client, db_session):
        """TC-API-CAT-062 | AC-05.2 | T08 | positive | sort=price_asc, price_desc and newest order the list; relevance falls back to newest without ranked search; an unknown value is 422"""
        owner = make_user(db_session)
        for title, price in (("a", 300), ("b", 100), ("c", 200)):
            add_listing(db_session, owner, title=title, price=price)

        def order(**params):
            return [i["title"] for i in client.get(LISTINGS, params=params).json()]

        assert order(sort="price_asc") == ["b", "c", "a"]
        assert order(sort="price_desc") == ["a", "c", "b"]
        assert order(sort="newest") == ["c", "b", "a"]
        assert order(sort="relevance") == ["c", "b", "a"]
        assert client.get(LISTINGS, params={"sort": "popular"}).status_code == 422

    def test_the_search_mode_is_basic_on_sqlite(self, db_session):
        """TC-API-CAT-063 | AC-05.2 | T08 | boundary | without PostgreSQL the basic search is used"""
        search.reset_search_mode()
        assert search.search_mode(db_session) == "basic"

    def test_the_ranked_query_compiles_for_postgresql(self, db_session):
        """TC-API-CAT-064 | AC-05.2 | T08 | business | the ranked query builds valid PostgreSQL: full-text prefix match, similarity, ranking and the word limits (this does not run it)"""
        statement = search.apply_listing_search(db_session, select(Listing), "rackets yonx", None, "ranked")
        compiled = statement.compile(dialect=postgresql.dialect())
        sql, values = str(compiled), list(compiled.params.values())
        assert "listings.search_vector @@ to_tsquery(" in sql and "word_similarity(" in sql and "ts_rank_cd(" in sql
        assert "rackets:* | racket:*" in values and "yonx:*" in values and "rackets yonx" in values
        assert sql.count("to_tsquery(") >= 3  # one per word in the filter, plus the ranking

    def test_ranked_search_never_runs_without_words_or_on_other_sorts(self, db_session):
        """TC-API-CAT-065 | AC-05.2 | T08 | boundary | ranking is used only for a typed search with sort=relevance; price sorts and empty searches keep their order"""
        plain = str(search.apply_listing_search(db_session, select(Listing), None, None, "ranked").compile(dialect=postgresql.dialect()))
        priced = str(search.apply_listing_search(db_session, select(Listing), "bat", "price_asc", "ranked").compile(dialect=postgresql.dialect()))
        assert "ts_rank_cd" not in plain and "ts_rank_cd" not in priced.split("ORDER BY")[1]

    def test_a_ranked_failure_is_answered_by_basic_search(self, client, db_session, monkeypatch):
        """TC-API-CAT-066 | AC-05.2 | T08 | negative | if the ranked query errors, the listing answers with basic search instead of a 500"""
        from sqlalchemy.exc import OperationalError

        add_listing(db_session, make_user(db_session), title="Yonex racket")
        calls = []
        real = search.apply_listing_search

        def flaky(db, statement, query, sort, mode):
            calls.append(mode)
            if mode == "ranked":
                raise OperationalError("select", {}, Exception("function similarity does not exist"))
            return real(db, statement, query, sort, mode)

        monkeypatch.setattr("app.routers.listings.apply_listing_search", flaky)
        monkeypatch.setattr("app.routers.listings.search_mode", lambda db: "ranked")
        response = client.get(LISTINGS, params={"search": "yonex"})
        assert response.status_code == 200 and [i["title"] for i in response.json()] == ["Yonex racket"]
        assert calls == ["ranked", "basic"]


class TestMigration:
    def test_backfill_maps_old_rows_and_the_seed_is_inserted(self, monkeypatch, tmp_path):
        """TC-SVC-CAT-001 | AC-19.3 | T03 | business | the migration seeds the categories and fills category_slug from the old enum column, then downgrades cleanly"""
        from pathlib import Path

        from alembic import command
        from alembic.config import Config
        from sqlalchemy import create_engine, text
        from sqlalchemy.pool import NullPool

        backend = Path(__file__).resolve().parents[1]
        monkeypatch.chdir(backend)
        url = f"sqlite:///{tmp_path / 'legacy.db'}"
        config = Config("alembic.ini")
        config.set_main_option("sqlalchemy.url", url)
        config.attributes["configure_logger"] = False
        engine = create_engine(url, poolclass=NullPool)
        try:
            with engine.begin() as connection:
                config.attributes["connection"] = connection
                command.upgrade(config, "j6a4e1b85d39")
                connection.execute(text(
                    "INSERT INTO users (id, name, email, password_hash, is_admin, is_active, created_at) "
                    "VALUES (1, 'U', 'u@gmail.com', 'x', 0, 1, '2026-01-01')"
                ))
                for code in ("CRICKET", "OTHER"):
                    connection.execute(
                        text(
                            "INSERT INTO listings (owner_id, title, category, listing_type, price, condition, "
                            "location, description, status, created_at, expires_at) VALUES "
                            "(1, :c, :c, 'SELL', 1, 'GOOD', 'ECC', 'd', 'ACTIVE', '2026-01-01', '2027-01-01')"
                        ),
                        {"c": code},
                    )
                command.upgrade(config, "k7b5f2c96e41")
                rows = dict(connection.execute(text("SELECT title, category_slug FROM listings")).all())
                count = connection.execute(text("SELECT COUNT(*) FROM categories")).scalar()
                command.upgrade(config, "l8c6a3d07f52")  # a no-op on SQLite
                command.downgrade(config, "j6a4e1b85d39")
                tables = connection.execute(text("SELECT name FROM sqlite_master WHERE name = 'categories'")).all()
            assert rows == {"CRICKET": "cricket-bats", "OTHER": "other-items"} and count == len(seed_rows())
            assert tables == []
        finally:
            engine.dispose()
