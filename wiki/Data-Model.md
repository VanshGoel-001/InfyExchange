# Data Model

Twenty tables, all defined with SQLAlchemy 2 declarative models in `backend/app/models/`. Revisions: `ee1edd3df3f3` initial schema (2026-10-19) → `b7c41d9e5a20` Google sign-in → `c3a8f1d27b64` enquiry deal flow, chat, notifications, blocks, reports → `d5b2e9a14c70` failed emails → `e7a3c1d94b52` pickup areas → `f2c9a6b17d34` notification actor, listing title and detail → `h4e2c9f63b17` notification expiry → `i5f3d0a74c28` idempotency keys and removal record → `j6a4e1b85d39` accounts (phone history, email codes, digest, avatars) and listing brand → `k7b5f2c96e41` categories → `l8c6a3d07f52` ranked search → `m9d7b4e18a63` listing reports and need offers → `n0e8c5f29b74` the Drinks subcategory (data only) → `o1f9d6a30c85` food courts → `p2a0e7b41d96` hero pins (`listings.hero_pinned_at`).

## Entity-relationship diagram

```mermaid
erDiagram
    USERS ||--o{ LISTINGS : owns
    USERS ||--o{ NEEDS : posts
    USERS ||--o{ INTERESTS : "expresses"
    USERS |o--o{ AUDIT_LOGS : "acts in"
    LISTINGS ||--o{ LISTING_IMAGES : has
    LISTINGS ||--o{ INTERESTS : receives
    INTERESTS ||--o{ MESSAGES : "chat"
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ USER_BLOCKS : blocks
    USERS ||--o{ REPORTS : files

    USERS {
        int id PK
        string name
        string email UK
        string phone UK "nullable"
        string password_hash "nullable"
        string google_sub UK "nullable"
        enum role
        bool is_admin
        bool is_active
        date joining_date
        datetime created_at
    }
    LISTINGS {
        int id PK
        int owner_id FK
        string title
        enum category
        enum listing_type
        int price
        string price_unit
        enum condition
        string location
        int pickup_area_id
        int block_no
        text description
        enum status
        datetime created_at
        datetime expires_at
        datetime hero_pinned_at
    }
    LISTING_IMAGES {
        int id PK
        int listing_id FK
        string cloudinary_public_id
        string image_url
        datetime created_at
    }
    INTERESTS {
        int id PK
        int listing_id FK
        int interested_user_id FK
        text message
        enum status "PENDING ACCEPTED REJECTED CLOSED"
        string decline_reply
        datetime last_activity_at
        datetime reminder_sent_at
        datetime deal_closed_at
        datetime returned_at
        bool received_confirmed
        datetime created_at
    }
    NEEDS {
        int id PK
        int user_id FK
        string title
        enum category
        enum need_type
        string duration
        int budget
        string location
        text description
        enum status
        datetime created_at
        datetime expires_at
    }
    AUDIT_LOGS {
        int id PK
        int actor_id FK
        string action
        string target_type
        string target_id
        string ip_address
        text details
        datetime created_at
    }
```

## Tables

### `users`

| Column | Type | Constraints / notes |
| --- | --- | --- |
| `id` | int | PK |
| `name` | varchar(100) | not null |
| `email` | varchar(255) | unique, indexed; stored lower-case |
| `phone` | varchar(20) | unique, indexed; **nullable** until a Google-created account completes its profile |
| `password_hash` | varchar(255) | Argon2id hash (via `pwdlib`); **nullable** for Google-only accounts |
| `google_sub` | varchar(64) | unique, indexed, nullable; Google's stable account id |
| `role` | enum `userrole` | `SE`, `DSE`, `SP_L1`, `SP_L2`; nullable until the profile is complete |
| `is_admin` | bool | default `false`; no API path sets it initially |
| `is_active` | bool | default `true`; `false` blocks all protected endpoints |
| `joining_date` | date | supplied at registration or in the complete-profile step; nullable until then |
| `created_at` | timestamp | naive UTC, `datetime.utcnow` |

`profile_complete` is a computed property (`phone`, `role` and `joining_date` all set), not a column. Migration `b7c41d9e5a20` relaxed the four NOT NULLs and added `google_sub`; it is backward compatible with the previous revision's code.

Relationships `listings`, `needs`, `interests` all use `cascade="all, delete-orphan"` and the FKs use `ON DELETE CASCADE`, so deleting a user removes everything they own. (The API has no user-deletion endpoint.)

### `listings`

| Column | Type | Notes |
| --- | --- | --- |
| `owner_id` | FK → `users.id` | cascade, indexed |
| `title` | varchar(150) | |
| `category` | enum `listingcategory` | indexed |
| `listing_type` | enum `listingtype` | indexed |
| `price` | int | whole rupees; default 0 |
| `price_unit` | varchar(30), null | e.g. `day`, `week` |
| `condition` | enum `itemcondition` | |
| `location` | varchar(100) | display text such as `ECC - 87`, kept in step with the two columns below (older code only wrote this one) |
| `pickup_area_id` | FK → `pickup_areas.id`, null | indexed; null only on rows written by the previous release |
| `block_no` | smallint, null | 1–100, only for areas with blocks |
| `description` | text | |
| `status` | enum `listingstatus` | default `ACTIVE`, indexed |
| `created_at`, `expires_at` | timestamp | both indexed; expiry = creation + 30 days |
| `hero_pinned_at` | timestamp | nullable; set when an admin pins the listing to the Home hero (earliest pin shown first; shown only while `ACTIVE` with a photo) |

### `food_courts`

Campus food courts shown on Night Cravings, edited by admins. `name` (unique), `location`, `walk_minutes`, `hours_json` (weekday → opening windows, campus time), `note`, `is_active`, `created_at`. Nothing references it. The migration fills it with the list supplied by the project owner on 2026-12-09, which came from public posts and guides.

### `pickup_areas`

`id`, `name` (varchar 60, unique), `has_blocks` (bool), `is_active` (bool), `sort_order` (int). Admin-editable; seeded with ECC (has blocks), GEC 1, GEC 2, Recreational Center, Food Court, Other. Never deleted, only hidden.

### `listing_images`

`listing_id` (FK cascade, indexed), `cloudinary_public_id` (varchar 255 – needed to delete the asset), `image_url` (varchar 1000, the Cloudinary `secure_url`), `created_at`. "First image" for cards is the row with the lowest `id`.

### `interests`

| Column | Notes |
| --- | --- |
| `listing_id` | FK cascade, indexed |
| `interested_user_id` | FK → `users.id` cascade, indexed |
| `message` | text, optional (API caps at 500 chars) |
| `status` | `PENDING` (default) / `ACCEPTED` ("Chatting") / `REJECTED` ("Declined") / `CLOSED`, indexed |
| `decline_reply` | varchar(200), optional one-line reply attached to a decline |
| `last_activity_at` | last message or owner action; the 48-hour reminder is measured from it (falls back to `created_at`) |
| `reminder_sent_at` | set when the 48-hour reminder fired; cleared by any message or "Still available" |
| `deal_closed_at` | set only on the one enquiry the owner closed the deal with |
| `returned_at` | rent/lend only: when the item came back |
| `received_confirmed` | the buyer's optional "Did you get it?" answer; NULL = not answered |
| `created_at` | |

Unique constraint **`unique_listing_interest (listing_id, interested_user_id)`** – one interest per user per listing.

### `messages`

`interest_id` (FK cascade), `sender_id` (FK cascade), `body` (text, API caps at 1000), `created_at`, `read_at` (set when the other person fetches the thread). Index `(interest_id, id)`. Deleted with the enquiry.

### `notifications`

`user_id` (FK cascade), `kind` (varchar 40: which template the SPA uses), `actor_id` (FK users **SET NULL**, who did it; null on older rows and system notices), `listing_title` (varchar 150, the title at the time, so it still reads after the listing is deleted), `detail` (varchar 120, one short plain-text extra, never contact details), `message` (varchar 300, **no longer sent or shown**: kept and still written so the previous release keeps working during a rollout), `interest_id` (FK **SET NULL**), `created_at`, `read_at`, `expires_at` (created_at + 30 days; indexed; every query ignores rows past it and the daily cleanup deletes them). Index `(user_id, read_at)`.

### `user_blocks`

`blocker_id`, `blocked_id` (both FK cascade, indexed), `created_at`. Unique `(blocker_id, blocked_id)`.

### `reports`

`reporter_id`, `reported_user_id` (FK cascade), `interest_id` (FK SET NULL), `reason` (varchar 500), `created_at`.

### `failed_emails`

`to_email`, `to_name`, `subject`, the rendered `html`, `reply_to_email`, `reply_to_name`, `error` (provider status/code only, never the recipient), `attempts`, `created_at`, `last_attempt_at`. A row exists only while an admin has not retried or discarded it; the daily cleanup deletes rows older than 30 days.

### `needs`

Mirror of listings for requests: `user_id`, `title`, `category` (shares the `listingcategory` enum), `need_type` (`BUY`/`RENT`/`BORROW`), `duration` (free text), `budget` (int, default 0), `location`, `description`, `status` (`ACTIVE`/`FULFILLED`/`CLOSED`), `created_at`, `expires_at`.

### `idempotency_keys`
One row per remembered write: `user_id` (FK, cascade), `key` (16-64 chars), `scope` (`listing.create`, `need.create`, `interest.create:<listing id>`, `message.send:<enquiry id>`), `resource_id` (what the first attempt created; empty only while it is still running), `created_at`. Unique on (`user_id`, `key`). Rows are claimed and completed in the same transaction as the write; the daily cleanup deletes rows older than `IDEMPOTENCY_KEY_HOURS` (24).

### `categories`
A two-level tree: `id`, `slug` (unique, kebab-case, never changes: it is in links and removal records), `label`, `icon` (a key from the fixed set of line icons in `src/utils/categoryIcons.js`), `parent_id` (empty for a main category), `applies_to` (`BOTH`, `LISTING`, `NEED`), `keywords` (comma-separated; feed search and the posting form's suggestions), `sort_order`, `is_active`, `created_at`. Listings and needs belong to a **subcategory** (one with a parent). Seeded by migration `k7b5f2c96e41` from `app/utils/category_seed.py` (7 main categories, about 106 subcategories); there is no kitchen category (not allowed on campus) and "Late-night snacks" applies to needs only. A category in use is hidden or merged, never deleted.

`listings.category_slug` and `needs.category_slug` hold the subcategory. The old `category` enum columns stay and are still written (the legacy value of the subcategory, `OTHER` for new ones) so the previous release keeps working during a rollout; a later release drops them and the `listingcategory` type.

### `listing_reports`
A member's report that a listing breaks the rules: `listing_id` (set null if the listing is removed), `listing_title` (a copy, so the report still reads after removal), `reporter_id` (cascade), `reason` (up to 500), `status` (`OPEN`, `RESOLVED`, `DISMISSED`), `note` (what the admin did or why it was dismissed), `resolved_by_id`, `resolved_at`, `created_at`. One open report per member per listing. Separate from `reports`, which are reports about a person in a chat.

### `need_offers`
Someone offering one of their own listings to the person who posted a need: `need_id`, `listing_id`, `offerer_id` (all cascade), `message` (up to 300), `status` (`PENDING`, `ACCEPTED`, `DECLINED`), `interest_id` (the enquiry opened on acceptance, set null if it goes), `created_at`, `decided_at`. Unique on (`need_id`, `listing_id`). Deleted with the need or the listing (in code too, for SQLite).

### `phone_history`
One row per phone number saved or changed: `user_id` (FK, cascade), `old_phone` (empty for the first number), `new_phone`, `changed_at`. Lets an admin trace a disputed number; numbers are never verified.

### `email_codes`
One live 6-digit code per member and purpose (`verify_email`, `reset_password`): `user_id` (FK, cascade), `purpose`, `code_hash` (HMAC-SHA256 with the server secret, never the code), `expires_at`, `attempts`, `created_at`. Unique on (`user_id`, `purpose`). Deleted when used, when expired, or after 5 wrong guesses.

### New columns in `j6a4e1b85d39`
- `users.phone_edit_count` (default 0) and `phone_updated_at`: the first number is free, then two changes.
- `users.email_verified_at`: set by the emailed code, by Google sign-up, or by a password reset. The migration sets it to `created_at` for every existing member.
- `users.pwd_changed_at`: tokens issued before it are refused.
- `users.last_seen_at`: updated at most once an hour.
- `users.digest_opt_in` (default true) and `last_digest_at`.
- `users.avatar_url` and `avatar_public_id`.
- `listings.brand` (optional, 60 characters).
- `users.phone` is now empty until the first post or enquiry; `role` and `joining_date` are optional.

### `removals`
One row per listing or need that is gone: `kind` (`LISTING`/`NEED`), `item_id` (the id it had; not a foreign key), `title`, `category`, `item_type`, `amount`, `owner_id` and `removed_by_id` (FKs, set null if the account is deleted; `removed_by_id` is empty for expiry), `reason` (`OWNER_SOLD`, `OWNER_UNAVAILABLE`, `OWNER_MISTAKE`, `OWNER_DELETED`, `ADMIN_REMOVED`, `EXPIRED`; plain text, not a database enum), `note` (the reason an admin typed, up to 200 characters), `created_at`. No contact details. The daily cleanup deletes rows older than `REMOVAL_RETENTION_DAYS` (90). Removals before this release have no row.

### `audit_logs`

| Column | Notes |
| --- | --- |
| `actor_id` | FK → `users.id`, **`ON DELETE SET NULL`**, indexed – audit rows outlive the admin |
| `action` | varchar(50), indexed: `UPDATE_USER`, `UPDATE_LISTING_STATUS`, `DELETE_LISTING`, `DELETE_NEED` |
| `target_type` | varchar(50), indexed: `USER`, `LISTING`, `NEED` |
| `target_id` | varchar(100), indexed; stringified ID |
| `ip_address` | varchar(45) – fits IPv6 |
| `details` | text; JSON-encoded (old/new values, titles, email) |
| `created_at` | indexed |

The table is append-only by convention; nothing in the code updates or deletes rows.

## PostgreSQL enum types

`userrole`, `listingtype`, `listingcategory` (shared by listings and needs), `itemcondition`, `listingstatus`, `intereststatus` (`CLOSED` was added by `ALTER TYPE … ADD VALUE` in `c3a8f1d27b64`), `needtype`, `needstatus`. PostgreSQL cannot remove an enum value, so that migration's `downgrade()` leaves `CLOSED` in the type. The migration's `downgrade()` explicitly drops these types because PostgreSQL does not drop them with the tables.

> Adding a value to a Python enum is **not** enough: the PostgreSQL enum type must be altered in a new migration (`ALTER TYPE ... ADD VALUE`), and autogenerate will not detect it.

## Lifecycle of records

```mermaid
stateDiagram-v2
    [*] --> ACTIVE: create (expires in 30 days)
    ACTIVE --> SOLD: close deal (sell / giveaway)
    ACTIVE --> RENTED: close deal (rent / lend)
    RENTED --> ACTIVE: mark returned
    ACTIVE --> UNAVAILABLE: admin PATCH
    ACTIVE --> [*]: owner/admin delete, or cleanup after expires_at
```

Owners no longer set a listing's status directly (`PUT` changes the price only); `SOLD` and `RENTED` come from closing a deal, `ACTIVE` from a return. Admins can still set any status. Cleanup deletes expired listings **except** `RENTED` ones, which are swept (or renewed on return) once they come back.

```mermaid
stateDiagram-v2
    [*] --> PENDING: enquiry sent
    PENDING --> ACCEPTED: owner accepts (chat opens)
    PENDING --> REJECTED: owner declines
    PENDING --> CLOSED: 7 days without an answer
    ACCEPTED --> CLOSED: owner closes the deal (this person: deal_closed_at set)
    ACCEPTED --> CLOSED: owner closes the deal with someone else
    PENDING --> CLOSED: owner closes the deal with someone else
    CLOSED --> PENDING: the same person enquires again while the item is Available
```

`REJECTED` is terminal. `CLOSED` is terminal until the same person enquires again about an Available item, which reopens the row. Only the deal winner's enquiry keeps a usable chat and contact reveal after closing.

## Time handling

All timestamps are **naive UTC** values created with `datetime.utcnow()` and stored in `TIMESTAMP WITHOUT TIME ZONE` columns. Expiry comparisons use `datetime.utcnow()` too. Clients should treat returned datetimes as UTC.

## Migrations

- Location: `backend/alembic/versions/`. Configuration: `backend/alembic.ini`, `backend/alembic/env.py`.
- `env.py` takes the URL from `settings.database_url_unpooled or settings.database_url` (never from `alembic.ini`), imports `app.models` so metadata is complete, and uses `compare_type=True`.
- Startup migration (`services/migration.py`) passes a live connection to Alembic via `config.attributes["connection"]` after taking a **PostgreSQL transaction-level advisory lock** (`pg_advisory_xact_lock(74193820416)`). Concurrent Cloud Run instances therefore serialise their `upgrade head`.
- `d5b2e9a14c70` (failed emails) is deliberately separate from `c3a8f1d27b64` so the one table added for email is easy to review on its own. `c3a8f1d27b64` also backfills `last_activity_at = now` for enquiries that were already `ACCEPTED`, so their first inactivity reminder comes 48 hours after the deploy, not at once.
- `e7a3c1d94b52` (pickup areas) adds the table, two nullable listing columns and the seed rows, and converts existing locations: `ECC87` / `ECC 92` become area ECC with that block; text that matches no area becomes `Other` and the original wording is dropped (by decision). It was run on SQLite only (including a test with old-style rows); run it on a Neon branch before relying on it.
- `m9d7b4e18a63` (reports, offers) only adds two tables the previous release never touches. Run on a scratch PostgreSQL database (up, down and up) and SQLite.
- `l8c6a3d07f52` (ranked search) is PostgreSQL only and **tolerant**: it creates the `pg_trgm` extension, a stored generated `listings.search_vector` (title and brand weight A, place C, description D) and two indexes inside a savepoint; if the database refuses, it logs a warning and skips, and basic search stays in use. Run on a scratch PostgreSQL database: up, down and up all work.
- `k7b5f2c96e41` (categories) adds the table, seeds it, adds nullable `category_slug` columns and backfills them from the enum (BADMINTON to `badminton-rackets`, and so on). Additive. Run on a scratch PostgreSQL database and SQLite.
- `j6a4e1b85d39` (accounts) only adds nullable or defaulted columns and two new tables, and marks existing members' emails as confirmed. Tested on SQLite only; try it on a Neon branch first.
- `i5f3d0a74c28` (idempotency keys, removals) only creates two new tables the previous release never touches. Tested on SQLite only; try it on a Neon branch first.
- `f2c9a6b17d34` (notification fields) only adds three nullable columns and a foreign key. `h4e2c9f63b17` (notification expiry) adds `expires_at` with a database default of now + 30 days, so rows the previous release inserts still get one, and sets every existing row to `created_at + 30 days`: notifications older than 30 days (including any old test rows) disappear from the bell as soon as it runs. Both were run on SQLite only; try them on a Neon branch first.
- Rollouts must stay backward-compatible with the previous Cloud Run revision (old code runs against the new schema while traffic shifts). Destructive changes need a staged plan; see [CI/CD & Deployment](CI-CD-and-Deployment.md#rollback).

Adding a migration:

```powershell
cd backend
alembic revision --autogenerate -m "add xyz"
# review the generated file – autogenerate misses enum value changes and renames
alembic upgrade head
```
