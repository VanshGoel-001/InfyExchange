# API Reference

Base path: every business route is under **`/api`**. In development the SPA reaches it through the Vite proxy (`/api` → `http://127.0.0.1:8000`); in production the SPA calls `https://<api-host>/api/...`.

Interactive docs: `/docs` (Swagger UI), `/redoc`, `/openapi.json` – **available only when `ENVIRONMENT` is not `production`**.

## Conventions

| Topic | Behaviour |
| --- | --- |
| Auth | `Authorization: Bearer <JWT>`. Obtain a token from `POST /api/auth/login`. Missing header → `403`/`401` from `HTTPBearer`; invalid/expired token → `401 Invalid or expired token`. |
| Deactivated user | Any protected call returns `403 Account is deactivated. Contact an administrator.` Log in and Google sign-in refuse with the same `403` and issue no token; log in says so only after the password matched (a wrong password still gets the plain `401`), and the login form shows that line as it is. |
| Admin | Routes under `/api/admin` require `is_admin`; otherwise `403 Administrative privileges required.` |
| Content type | JSON bodies, except `POST /api/listings` which is `multipart/form-data`. |
| Validation errors | `422` with `{"detail": "<msg>"}` for one error or `{"detail": ["field: msg", ...]}` for several. |
| Ids | Every id in a path, query or body is 1–2 147 483 647 (a PostgreSQL `integer`); anything else is a `422`, never a database error (`app/utils/ids.py`). |
| Server errors | `500` with a generic `detail`; internals are logged, never returned. |
| Pagination | `skip` (≥0, default 0) and `limit` (default 20 for public/user lists, 50 for admin lists; max 100, or 200 for most admin lists, 100 for audit logs). No total count on public lists. |
| Ordering | Newest first (`created_at DESC`). |
| Timestamps | Naive UTC datetimes serialised as ISO-8601 strings without a timezone suffix. |
| Correlation | Send `X-Request-ID` (`[A-Za-z0-9_.-]{1,64}`) to choose your own ID; otherwise one is generated. Always echoed back in the response header (including on a crash, and exposed to the browser through CORS). A `500` answers `{"detail": <generic text>, "ref": <the request id>}` and logs the full error with that id; nothing else about the fault leaves the server. The SPA shows the `ref` to admins only. |
| Rate limiting | Exceeding a limit returns `429` with `Retry-After: <window seconds>`. See [Rate limits](#rate-limits). |

## Enumerations

| Enum | Values |
| --- | --- |
| `UserRole` | `SE`, `DSE`, `SP_L1`, `SP_L2` |
| `ListingType` | `SELL`, `RENT`, `LEND`, `GIVEAWAY` |
| `ListingCategory` (**legacy**: the old fixed list, still written to the old enum columns and accepted from older clients) | `BADMINTON`, `TABLE_TENNIS`, `POOL_SNOOKER`, `SQUASH`, `TENNIS`, `CRICKET`, `FOOTBALL`, `BASKETBALL`, `OTHER` |
| `ItemCondition` | `NEW`, `LIKE_NEW`, `GOOD`, `FAIR`, `POOR` |
| `ListingStatus` | `ACTIVE` (shown as **Available**), `SOLD`, `RENTED` (shown as **Lent out**), `UNAVAILABLE` (admin only) |
| `InterestStatus` | `PENDING` (**Pending**), `ACCEPTED` (**Chatting**), `REJECTED` (**Declined**), `CLOSED` (**Closed**). The stored names are unchanged for backward compatibility; the SPA maps them to words in `src/utils/labels.js` |
| `NeedType` | `BUY`, `RENT`, `BORROW` |
| `NeedStatus` | `ACTIVE`, `FULFILLED`, `CLOSED` |

## Endpoint summary

| Method | Path | Auth | Rate-limit bucket | Purpose |
| --- | --- | --- | --- | --- |
| GET | `/` | – | – | Liveness banner |
| GET | `/health` | – | – | Health check (used by Docker `HEALTHCHECK` and the deploy workflow) |
| POST | `/api/auth/register` | – | `register` (IP) | Create account |
| POST | `/api/auth/login` | – | `login` (IP) + per-account | Obtain JWT |
| POST | `/api/auth/google` | – | `login` (IP) | Sign in / sign up with a Google ID token |
| GET | `/api/auth/me` | user | – | Current user |
| GET | `/api/users/me` | user | – | Current user (same payload) |
| POST | `/api/users/me/complete-profile` | user | – | Role and joining date for an account without them (kept for older clients; `PATCH /users/me` does the same) |
| PATCH | `/api/users/me/phone` | user | `action` | Save the first phone number, or change it (twice at most) |
| POST | `/api/users/me/password` | user | `action` | Change the password, or add a first one to a Google account |
| POST, DELETE | `/api/users/me/avatar` | user | `action` | Set, replace or remove the profile photo |
| POST | `/api/auth/resend-verification` | user | `action` | Email a 6-digit code to confirm the address |
| POST | `/api/auth/verify-email` | user | `action` | Confirm the address with the code |
| POST | `/api/auth/forgot-password` | public | `code`, 3/hour per address | Email a password reset code |
| POST | `/api/auth/reset-password` | public | `code` | Set a new password with the code |
| POST | `/api/email/unsubscribe` | public (signed token) | `code` | Stop the daily digest |
| PATCH | `/api/users/me` | user | – | Change role and/or joining date |
| GET | `/api/users/me/summary` | user | – | Activity counters |
| POST | `/api/listings` | user | `create-listing` | Create listing (+ images) |
| GET | `/api/pickup-areas` | – | `read-pickup-areas` | Active pickup areas for the item form and filter |
| GET | `/api/food-courts` | – | `read-food-courts` | Food courts shown on Night Cravings |
| GET | `/api/listings` | – | `read-listings` | Search active listings |
| GET | `/api/listings/facets` | – | `read-listings` | Counts per filter value for Browse |
| GET | `/api/listings/pinned` | – | `read-listings` | Listings an admin pinned to the Home hero (active, with a photo, at most two, earliest pin first) |
| GET | `/api/listings/me` | user | – | My listings (any status) |
| GET | `/api/listings/{id}` | – | – | Listing detail |
| PUT | `/api/listings/{id}` | owner | `action` (per user) | Change the price (the only editable field) |
| POST | `/api/listings/{id}/mark-returned` | owner | `action` (per user) | A lent-out item is back: Available again |
| DELETE | `/api/listings/{id}` | owner | – | Delete listing + images |
| POST | `/api/interests/listing/{listing_id}` | user | `create-interest` | Express interest |
| GET | `/api/interests/received` | user | – | Interests on my listings |
| GET | `/api/interests/sent` | user | – | Interests I sent |
| PATCH | `/api/interests/{id}/accept` | listing owner | – | Accept (opens a chat) |
| PATCH | `/api/interests/{id}/reject` | listing owner | – | Decline, with an optional quick reply |
| POST | `/api/interests/{id}/close-deal` | listing owner | `action` (per user) | Sold / rented / lent / given to this person |
| POST | `/api/interests/{id}/still-available` | listing owner | `action` (per user) | Answer the 48-hour reminder |
| POST | `/api/interests/{id}/received` | the buyer | `action` (per user) | Optional "Did you get it?" answer |
| GET | `/api/interests/{id}/contact` | participant | `contact` | Reveal counterparty contact |
| GET | `/api/interests/{id}/chat` | participant | `poll` (per user) | Chat state + messages newer than `after_id` (marks theirs read) |
| POST | `/api/interests/{id}/messages` | participant | `chat` (per user) | Send a message |
| POST | `/api/interests/{id}/report` | participant | `action` (per user) | Report the other person to admins |
| POST / DELETE | `/api/interests/{id}/block` | participant | `action` (per user) | Block / unblock the other person |
| GET | `/api/notifications` | user | `poll` (per user) | Bell: newest notifications + unread count |
| POST | `/api/notifications/read-all`, `/api/notifications/{id}/read` | user | `action` (per user) | Mark read |
| POST | `/api/needs` | user | `create-need` | Create need |
| GET | `/api/needs` | – | `read-needs` | Search active needs |
| GET | `/api/needs/me` | user | – | My needs |
| GET | `/api/needs/{id}` | – | – | Need detail |
| DELETE | `/api/needs/{id}` | owner | – | Delete need |
| GET | `/api/admin/stats` | admin | `admin` | Platform counters |
| GET | `/api/admin/users` | admin | `admin` | List/search users |
| PATCH | `/api/admin/users/{id}` | admin | `admin` | Activate/deactivate, grant/revoke admin |
| GET | `/api/admin/listings` | admin | `admin` | List/search all listings |
| PATCH | `/api/admin/listings/{id}/status` | admin | `admin` | Set listing status |
| POST | `/api/admin/listings/{id}/pin` | admin | `admin` | Pin a listing to the Home hero |
| DELETE | `/api/admin/listings/{id}/pin` | admin | `admin` | Unpin it |
| DELETE | `/api/admin/listings/{id}` | admin | `admin` | Remove listing |
| GET | `/api/admin/needs` | admin | `admin` | List/search all needs |
| DELETE | `/api/admin/needs/{id}` | admin | `admin` | Remove need |
| GET | `/api/admin/reports` | admin | `admin` | Chat reports from users |
| GET | `/api/admin/failed-emails` | admin | `admin` | Emails the provider refused |
| POST | `/api/admin/failed-emails/{id}/retry` | admin | `admin` | Send a failed email again |
| DELETE | `/api/admin/failed-emails/{id}` | admin | `admin` | Discard a failed email |
| GET | `/api/admin/audit-logs` | admin | `admin` | Read audit trail |
| GET | `/api/admin/removals` | admin | `admin` | Removed listings and needs: what, whose, who, when, why |

Rate-limit buckets are keyed by `<scope>:<client IP>`, except those marked *per user*, which are keyed by the signed-in account (many trainees share one campus address); see [Rate limits](#rate-limits) for numbers.

---

## Authentication

### `POST /api/auth/register` → `201 UserResponse`

```json
{
  "name": "Asha Rao",
  "email": "asha@gmail.com",
  "phone": "9876543210",
  "password": "Passw0rd1",
  "role": "SE",
  "joining_date": "2026-01-05"
}
```

| Field | Rules |
| --- | --- |
| `name` | 2–100 chars (trimmed before saving) |
| `email` | valid email; lower-cased; must end with `@<domain>` for a domain in `ALLOWED_EMAIL_DOMAINS` (default `gmail.com`; an empty setting also falls back to `gmail.com`) |
| `phone` | An Indian mobile number. ASCII spaces, hyphens and a leading `+91` are stripped (tabs, no-break spaces and look-alikes are refused), then it must match `^[6-9][0-9]{9}$` (ASCII digits only). Stored as the bare 10 digits. 15-digit, 12-digit (`91…` without `+`), wrong-prefix and non-ASCII-digit input is a `422` |
| `password` | 8–100 chars, ≥1 letter and ≥1 digit |
| `role` | `UserRole` |
| `joining_date` | ISO date, not in the future |

Errors: `400` disallowed domain · `409 Email already registered` · `409 Phone number already registered` · `409 Email or phone number already registered` (two simultaneous registrations; the unique constraint caught the second) · `422` validation · `429` rate limit.

### `POST /api/auth/login` → `200 {"access_token": "...", "token_type": "bearer"}`

Body: `{"email": "...", "password": "..."}`. Wrong email and wrong password return the **identical** `401 Invalid email or password`. Two limiters apply (per IP and per hashed account) – see below.

### `GET /api/auth/me` and `GET /api/users/me` → `UserResponse`

```json
{ "id": 1, "name": "...", "email": "...", "phone": "...", "role": "SE",
  "is_admin": false, "is_active": true, "joining_date": "2026-01-05",
  "created_at": "2026-02-01T10:00:00", "profile_complete": true }
```

`password_hash` and `google_sub` are never returned (tested). `phone`, `role` and `joining_date` are `null` and `profile_complete` is `false` for a Google-created account that has not finished the profile step.

### `POST /api/auth/google` → `200 {"access_token": "...", "token_type": "bearer"}`

Body: `{"credential": "<Google ID token>"}` (1–4096 chars). The token is verified server-side: RS256 signature against Google's published keys (algorithm pinned), `aud` equal to `GOOGLE_CLIENT_ID`, issuer `accounts.google.com`, expiry (10 s leeway) and `email_verified`. Then:

- A known Google account id (`sub`) signs in. A new one creates a user with `name`/`email` from Google and no password, phone, role or joining date.
- The email must pass the same `ALLOWED_EMAIL_DOMAINS` rule as registration (`400`).
- An email that already belongs to a **password** account is refused (`409 An account with this email already exists. Please log in with your password.`). Accounts are never merged automatically, because registration does not prove mailbox ownership.
- Deactivated users get `403`.

Errors: `401 Google sign-in failed. Please try again.` (any bad credential, deliberately generic) · `503` when `GOOGLE_CLIENT_ID` is empty or Google's keys cannot be fetched · `422` · `429` (shares the `login` bucket).

### `POST /api/users/me/complete-profile` → `200 UserResponse`

Body: `{"phone": "9876543210", "role": "DSE", "joining_date": "2026-01-15"}`. `phone` follows the same Indian-mobile rule as registration (stripped, then `^[6-9][0-9]{9}$`), `joining_date` must not be in the future, unknown fields are rejected (`422`). `409` if the profile is already complete or the phone belongs to someone else. Until this succeeds, creating a listing, need or interest returns `403 Please complete your profile first.`

### `PATCH /api/users/me` → `200 UserResponse`

Body: `role` and/or `joining_date` (at least one). Name, email and phone are not editable: any other field is a `422`. `409` while the profile is incomplete.

### `GET /api/users/me/summary` → `UserActivitySummary`

`my_listings_count`, `my_needs_count`, `my_interests_count` (sent), `requests_received_count`, `pending_requests_received_count`.

---

## Listings

### `POST /api/listings` → `201 ListingDetailResponse`

`multipart/form-data` fields:

| Field | Type | Rules |
| --- | --- | --- |
| `title` | string | 2–150 (at least 2 characters once surrounding spaces and invisible format characters such as U+200B are removed; `422 title: …` otherwise) |
| `category` | `ListingCategory` | required |
| `listing_type` | `ListingType` | required |
| `price` | int | 0 to 10 000 000, default 0; ASCII digits only, spaces around them trimmed as the form trims them (`500.00` or `५००` is a `422`; the same for `PUT` price and a need's `budget`) |
| `price_unit` | string | ≤30; only meaningful for `RENT` |
| `condition` | `ItemCondition` | required |
| `pickup_area_id` | int | required; an **active** pickup area (`422 Choose a pickup area from the list` otherwise). The old free-text `location` field is no longer read |
| `block_no` | int | optional, 1–100; only for an area with `has_blocks` (`422 <area> has no block numbers` otherwise) |
| `description` | string | 2–2000 |
| `images` | file[] | ≤ `MAX_IMAGES_PER_LISTING` (5); JPEG/PNG/WebP; ≤ `MAX_IMAGE_SIZE_MB` (5) each; magic-byte checked; at least `MIN_IMAGE_WIDTH` (600) px wide |

Server-side rules (verified in `routers/listings.py`):

- `LEND` and `GIVEAWAY` force `price = 0` and `price_unit = null`.
- `SELL` and `RENT` require `price > 0` (`400`).
- `RENT` without `price_unit` defaults to `"day"`.
- The listing's `location` text is built by the server as `<area>` or `<area> - <block>` (e.g. `ECC - 87`) and returned together with `pickup_area_id`, `pickup_area` and `block_no`.
- **Duplicate guard:** same owner + title + type + price + pickup area + block + description within `DUPLICATE_SUBMISSION_WINDOW_SECONDS` (60) returns the existing listing instead of creating another (still HTTP 201).
- `expires_at = now + LISTING_EXPIRY_DAYS` (30 days).
- Each image is stored by Cloudinary as WebP, limited to `MAX_IMAGE_WIDTH` (1200) px wide, with metadata (EXIF) stripped and a random name; the uploaded filename is never used. A width under `MIN_IMAGE_WIDTH` is rejected after upload and the stored copy is removed. Not verified against a live Cloudinary account (the transformation arguments are covered by tests; the result is not).
- If any image fails, uploaded images are deleted, the listing is deleted, and the response is `400`. Our own validation messages (type, size, width) are returned as they are; any other failure is `Failed to upload images. Please try again.`

### `GET /api/listings` → `ListingResponse[]`

Public. Only `ACTIVE`, non-expired listings.

| Query | Type | Matching |
| --- | --- | --- |
| `search` | string | case-insensitive substring of **title** |
| `category`, `listing_type`, `condition` | enum | exact |
| `location` | string | case-insensitive substring of the display text (kept for old links; the SPA uses the two below) |
| `pickup_area_id` | int | exact |
| `block_no` | int 1–100 | exact |
| `min_price`, `max_price` | int ≥0 | inclusive bounds |
| `skip`, `limit` | int | `limit` 1–100, default 20 |

`ListingResponse` adds `pickup_area_id`, `pickup_area`, `block_no`, `owner_name`, `owner_role`, and `image_url` (the first image by lowest `id`).

The response header `X-Total-Count` (exposed to the SPA through CORS) is the number of listings that match the filters, whatever `skip` and `limit` return.

### `GET /api/listings/facets`

Takes the same filters as `GET /api/listings` (not `sort`, `skip` or `limit`). Returns `{total, listing_types, categories, conditions, pickup_areas, price_histogram}`. Each of the four groups maps a value (type code, subcategory slug, condition code, pickup area id) to the number of active listings it would give with every *other* filter kept; values with none are absent. `price_histogram` is 16 buckets of ₹250 for sale and rent listings (the last also holds everything above ₹4,000) and ignores the price filter.

### `GET /api/listings/me` → `ListingResponse[]`

Own listings in **all** statuses, including expired ones not yet cleaned up. Only `skip`/`limit`; the SPA filters client-side.

### `GET /api/listings/{id}` → `ListingDetailResponse`

Besides the list fields and `images`, the detail answer has `owner_verified` (the owner confirmed their email) and `owner_joined` (when their account was made), for the owner card. No contact details.

Public, and **not limited to `ACTIVE`**: `SOLD`/`RENTED`/`UNAVAILABLE` listings are still returned by ID. Returns `404 Listing has expired` only when status is `ACTIVE` and `expires_at` has passed. Includes `images: [{id, image_url}]`.

### `PUT /api/listings/{id}` → `ListingResponse`

Owner only (`403 You can only edit your own listing`). Body: `{"price": 450}` and nothing else. **The price is the only thing an owner can change after posting**; any other field (`title`, `status`, `location`, …) is a `422`, not silently ignored.

- `price` is a whole number from 1 to 10 000 000.
- Only an `ACTIVE` item can be edited (`400 Only available items can be edited`).
- Only `SELL` and `RENT` items have a price (`400 Free items have no price to change`).
- A real change notifies, in the app only, every buyer whose enquiry is `ACCEPTED` (chatting). An unchanged price is a no-op.

### `POST /api/listings/{id}/mark-returned` → `ListingResponse`

Owner only. For a `RENTED` (lent-out) item (`400 This item is not out on loan` otherwise): sets the listing back to `ACTIVE`, stamps `returned_at` on the enquiry the deal was closed with and notifies that borrower. If the listing's 30 days ran out during the loan, `expires_at` is renewed so the Available item does not vanish from search.

### `DELETE /api/listings/{id}` → `{"message": "Listing deleted successfully"}`

Owner only. First notifies (in the app) everyone with a `PENDING` or `ACCEPTED` enquiry, or who is currently borrowing the item, that it was removed; then deletes each Cloudinary image and the row (cascading images, enquiries and chat messages). An admin deleting a listing does **not** send these notices.

---

## Interests

### `POST /api/interests/listing/{listing_id}` → `201 InterestResponse`

Body: `{"message": "optional, ≤500 chars"}`.

`404` listing missing · `400` own listing · `400 This listing is no longer active` (status ≠ `ACTIVE`) · `400 This listing has expired` · `409 You already showed interest` (unique per listing + user; also when two identical submissions race). A person whose earlier enquiry is `CLOSED` is not blocked: that same row is reopened as `PENDING` (new message, `created_at` and `last_activity_at` reset, deal fields cleared) and the response is `201`. `PENDING`, `ACCEPTED` and `REJECTED` enquiries still give `409`.

### `GET /api/interests/received` / `GET /api/interests/sent` → `InterestResponse[]`

`received` = interests on listings I own; `sent` = interests I created. Each item carries `listing_title`, `listing_image_url`, `interested_user_name`, `interested_user_role`.

### `GET /api/interests/received` and `/sent` additions

Each item also carries `listing_owner_name`, `listing_owner_avatar_url`, `listing_price` and `listing_price_unit` for the inbox. The chat state carries `other_verified`.

Each item also carries `listing_type`, `listing_status`, `decline_reply`, `deal_closed_at`, `returned_at`, `received_confirmed` and `unread_count` (messages from the other person this user has not opened).

### `PATCH /api/interests/{id}/accept` → `InterestResponse`

Only the **listing owner** (`403`), only while `PENDING` (`400`), and only while the item is still `ACTIVE` (`400 This item is no longer available`). `403 You can no longer accept this enquiry` while either of the two has blocked the other (the wording does not say who). Sets `ACCEPTED` ("Chatting") and tells the buyer in the app. The listing stays Available and other enquiries are untouched, so an owner can chat with several people at once.

### `PATCH /api/interests/{id}/reject` → `InterestResponse`

Owner only, `PENDING` only. Optional body `{"reply": "…"}` (≤ 200 chars, blank = none); **no body is fine** (one-tap decline). The reply is stored as `decline_reply`, shown to the buyer and included in their notification.

### `POST /api/interests/{id}/close-deal` → `InterestResponse`

Owner only, for an `ACCEPTED` enquiry on an `ACTIVE` item (`400` otherwise). Sets the listing to `SOLD` (sell / giveaway) or `RENTED` (rent / lend); sets this enquiry `CLOSED` with `deal_closed_at`; sets every other `PENDING` or `ACCEPTED` enquiry on the item to `CLOSED` (without `deal_closed_at`) and tells those buyers it is no longer available. The listing row is locked (`SELECT … FOR UPDATE`) so two simultaneous closes cannot both win.

### `POST /api/interests/{id}/still-available` → `InterestResponse`

Owner only, `ACCEPTED` only. Resets `last_activity_at` and clears the reminder, so the 48-hour clock starts again.

### `POST /api/interests/{id}/received` → `InterestResponse`

Body `{"received": true|false}`. Only the buyer the deal was closed with (`403`), only after `close-deal` (`400`). Optional and non-blocking: nothing else waits on it. The owner is notified of the answer.

### `GET /api/interests/{id}/contact` → `{"name","email","phone"}`

`403` once either person has blocked the other, even for an accepted enquiry or a closed deal; unblocking restores it.

Allowed while the enquiry is `ACCEPTED` **and** for the one enquiry the deal was closed with (`CLOSED` with `deal_closed_at`), so the two people can still arrange the handover. `403` for pending, declined and closed-out enquiries, and `403 You are not part of this connection` for anyone but the owner and the interested user. This is still the only API route that returns an email or phone number.

---

## Chat

One thread per enquiry, polled (no WebSockets). Open while the enquiry is `ACCEPTED`, and for the deal winner until a lent item is returned; read-only afterwards. Only the two participants may read or write (`403 You are not part of this conversation`).

### `GET /api/interests/{id}/chat?after_id=0` → `ChatState`

One call for the whole screen: the enquiry and item state (`status`, `listing_status`, `price`, `i_am_owner`, `other_name`, `can_send`, `blocked_by_me`, `deal_closed_at`, `returned_at`, `received_confirmed`, `reminder_pending`) plus `messages` with `id > after_id`. With `after_id=0` it returns the newest 200 messages oldest-first; otherwise up to 200 newer ones. Fetching marks the other person's messages as read. It never carries email or phone. `can_send` is false for blocked pairs in **both** directions, and the response never says who blocked whom.

### `POST /api/interests/{id}/messages` → `201 {id, sender_id, body, created_at}`

Body `{"body": "…"}`, 1–1000 characters after trimming. `403 You cannot message this person.` if either side blocked the other; `403 This chat is closed.` when the chat is not open. The recipient gets one bell notification for the first unread message only; further messages while theirs is unread add none.

### `POST /api/interests/{id}/report` → `201`

Body `{"reason": "…"}`, 5–500 characters. Stored for admins (`GET /api/admin/reports`). Reporting changes nothing for the two people.

### `POST` and `DELETE /api/interests/{id}/block`

Blocks or unblocks the other person *in this enquiry*. The block is between two accounts, so it also silences any other chat they share, and it stops that person sending you new enquiries (`403 You cannot send an enquiry for this item.`, deliberately vague). Both calls are idempotent.

---

## Notifications

### `GET /api/notifications?limit=20` → `{"unread_count", "items": [{id, kind, actor_name, listing_id, listing_title, detail, interest_id, created_at, read}]}`

`limit` 1–50 (the bell asks for 20). Only notifications that have **not expired** (`expires_at` is 30 days after creation, `NOTIFICATION_EXPIRY_DAYS`) are returned or counted. `unread_count` is counted over exactly what the list can show, so the badge matches it. **No sentence is sent**: the SPA words each notification from these fields (`utils/notifications.js`) and shows them as plain text; there are no links in a notification. `actor_name` is who did it (cleaned and clipped to 40 characters), `listing_title` the title at the time (≤150), `detail` one short plain-text extra (a chat preview ≤80 with links replaced by the word "link", a price change such as `₹1,23,456 to ₹99,000`, or the code `received` / `not_received` for `received_answer`). Contact details never appear. `interest_id` is the chat or enquiry to open (null once the enquiry is gone).

**A notification that needs a sender and has none is hidden** (not shown under a made-up name): every kind except `enquiry_expired` and `enquiry_closed` needs a named actor. Rows written before the structured columns existed get their actor worked out from their enquiry; if that is gone too, they are hidden. Nobody is notified about their own action (`notify()` skips a notification whose actor is the recipient).

### `POST /api/notifications/read-all`, `POST /api/notifications/{id}/read`, `DELETE /api/notifications/{id}`, `DELETE /api/notifications`

`read-all` marks every live notification read. `{id}/read` and `DELETE {id}` answer `{"unread_count"}` (the new badge number). `DELETE /api/notifications` deletes **all** of the caller's notifications (the SPA asks "Clear all? Yes / No" first) and answers `{"unread_count": 0}`. Another member's notification, an expired one and one that does not exist are all the same `404`, so ids cannot be probed. Deleting uses the `notifications-delete` rate-limit bucket.

Notification kinds: `enquiry_received`, `enquiry_accepted`, `enquiry_declined`, `enquiry_closed`, `enquiry_expired`, `deal_closed`, `new_message`, `price_changed`, `item_returned`, `listing_removed`, `received_answer`, `completion_reminder`.

---

## Needs

### `POST /api/needs` → `201 NeedResponse`

JSON body:

| Field | Rules |
| --- | --- |
| `title` | 2–150 |
| `category` | `ListingCategory` |
| `need_type` | `BUY` / `RENT` / `BORROW` |
| `duration` | optional, ≤100 (free text, e.g. "2 weeks") |
| `budget` | int 0 to 10 000 000, default 0 |
| `location` | 2–100 |
| `description` | 2–2000 |

Duplicate guard (60 s, same user/title/type/budget/location/description) returns the existing record. Expiry uses `LISTING_EXPIRY_DAYS` (30). Response includes `user_name`.

### `GET /api/needs` → `NeedResponse[]`

Public; active and non-expired only. Filters: `search` (title substring), `category`, `need_type`, `location` (substring), `skip`, `limit`.

### `GET /api/needs/me`, `GET /api/needs/{id}`, `DELETE /api/needs/{id}`

`/me` lists the caller's needs. `{id}` is public (`404 Need has expired` for expired-but-active). `DELETE` is owner only (`403 You can only delete your own need`). There is no update endpoint for needs.

---

## Admin (`/api/admin/*`)

The router-level dependencies run `get_current_admin` and the `admin` rate limiter for **every** admin route.

### `GET /api/admin/stats`

`total_users`, `active_users`, `total_listings`, `active_listings`, `total_needs`, `active_needs`, `total_interests`, `accepted_interests`, `pending_interests`, `rejected_interests` (shown as Declined), `total_reports`, `failed_emails`. Members who are deactivated = `total_users - active_users`.

### Users

- `GET /api/admin/users?skip&limit(≤200)&search&status` → `{total, items[]}`; search matches name or email (case-insensitive substring); `status` is `active` or `deactivated` (`422` otherwise). Items include email, phone, role, flags, `joining_date`, `created_at`.
- `PATCH /api/admin/users/{id}` body `{"is_active"?: bool, "is_admin"?: bool}`. An admin cannot set their own `is_admin` to `false` (`400 Cannot revoke your own admin rights.`). An admin also cannot deactivate their own account (`400 Cannot deactivate your own account.`), which would lock them out with no way back through the API. A no-op change writes no audit entry. Audit action: `UPDATE_USER`.

### Pickup areas

- `GET /api/admin/pickup-areas` → every area including hidden ones (`id`, `name`, `has_blocks`, `is_active`, `sort_order`).
- `POST /api/admin/pickup-areas` body `{"name", "has_blocks"?}` → `201`. Names are trimmed and unique ignoring case (`409` otherwise); a new area goes to the end of the list. Audit: `CREATE_PICKUP_AREA`.
- `PATCH /api/admin/pickup-areas/{id}` body with any of `name`, `has_blocks`, `is_active`. Renaming or turning blocks off rewrites the `location` text of the listings in that area. Hiding an area (`is_active: false`) keeps it on existing listings but removes it from `GET /api/pickup-areas`. There is no delete. Audit: `UPDATE_PICKUP_AREA` with the changes.

### Food courts

- `GET /api/food-courts` → shown courts as `{id, name, location, walk_minutes, hours, note}`. `hours` maps a weekday name to opening windows such as `"07:00-10:30, 19:00-22:00"`; an empty or missing day is closed, `24:00` may end a window, and a window ending before it starts runs past midnight. Times are campus (India) time.
- `GET /api/admin/food-courts` → every court including hidden ones (`is_active`).
- `POST /api/admin/food-courts` `{name, hours, location?, walk_minutes? (1–120), note?}` → `201`. Names are unique ignoring case (`409`); badly written hours are `422`. Audit: `CREATE_FOOD_COURT`.
- `PATCH /api/admin/food-courts/{id}` with any of those plus `is_active`. No delete. Audit: `UPDATE_FOOD_COURT`.

### Listings

- `GET /api/admin/listings?status_filter&search&skip&limit(≤200)` → `{total, items[]}` with owner name/email and `image_count`.
- `PATCH /api/admin/listings/{id}/status?status=<ListingStatus>` – **status is a query parameter, not a body**. Audit: `UPDATE_LISTING_STATUS` with old/new status.
- `POST /api/admin/listings/{id}/pin` – body `{"replace_listing_id": <id>}` (optional). Pins the listing to the Home hero. Only an `ACTIVE` listing with at least one photo (`400` otherwise). Two slots: with two already shown, `409 "Two listings are already pinned. Choose one to replace."` unless `replace_listing_id` names one of them (`400` if it is not pinned). Pinning an already-pinned listing is a no-op `200`. Audit: `PIN_LISTING_HERO`, plus `UNPIN_LISTING_HERO` for a replaced pin. A pin on a listing that later stops being `ACTIVE` is not shown and does not take a slot.
- `DELETE /api/admin/listings/{id}/pin` – unpins (no-op if not pinned); audit: `UNPIN_LISTING_HERO`. `GET /api/admin/listings` rows carry `hero_pinned` (true only while the pin is shown).
- `DELETE /api/admin/listings/{id}` – removes the row (cascading); audit: `DELETE_LISTING`. *It does not delete the Cloudinary images* (see [Known Limitations](Known-Limitations-and-Gaps.md)).

### Needs

- `GET /api/admin/needs?status_filter&search&skip&limit(≤200)` → `{total, items[]}`.
- `DELETE /api/admin/needs/{id}` – audit: `DELETE_NEED`.

### Reports

`GET /api/admin/reports?skip&limit(≤100)` → `{total, items[]}`, newest first: reporter, reported person (name, email), item title, reason. Read-only, so nothing is audited.

### Failed emails

Emails the provider refused are stored (already rendered) until an admin decides.

- `GET /api/admin/failed-emails?skip&limit(≤100)` → `{total, items[]}`: `to_email`, `subject`, `error`, `attempts`, timestamps.
- `POST /api/admin/failed-emails/{id}/retry` sends the stored message again. Success deletes the row. A repeat failure is `502`, raises `attempts` and keeps the row. With no provider configured it is `409` and the row is kept (the console adapter would otherwise "succeed" and lose it). Audit action `RETRY_EMAIL` (details: subject and `sent`/`failed`, never the address).
- `DELETE /api/admin/failed-emails/{id}` discards it. Audit action `DISCARD_EMAIL`.
- Unresolved rows are removed by the daily cleanup after 30 days (they hold an address and a message body).

### Audit log

**Your data, reports and offers (revision `m9d7b4e18a63`).**

- `GET /users/me/export` (login, rate-limited): the member's own data as a JSON attachment (profile, phone history, listings, needs, enquiries sent, a count-free list of enquiries received, and the messages they wrote). Never another member's name, email, phone or words.
- `DELETE /users/me` `{password}` (or `{code}` for an account with no password): deletes the account and everything of the member's. `422` for a wrong password or code; `409` for the only remaining admin. `POST /users/me/delete-code` emails the 6-digit code (`400` if the account has a password, `429` within a minute of the last code).
- `POST /listings/{id}/report` `{reason}` (confirmed email): `400` for your own listing, `409` while you already have an open report on it. Admin: `GET /admin/listing-reports?status=` (open first) and `PATCH /admin/listing-reports/{id}` `{action: "resolve"|"dismiss", note?}`; `GET /admin/stats` adds `open_listing_reports`.
- `POST /needs/{id}/offers` `{listing_id, message?}`: offer one of your own available listings for someone else's active need (`409` if already offered, `403` if blocked). `GET /offers/received` and `GET /offers/sent`. `PATCH /offers/{id}/accept` and `/decline`, only by the need's owner: accepting opens an accepted enquiry on the offered listing (reusing an earlier one by the same person) with the need's owner as the interested person, so chat and the contact reveal work as usual. Offers carry no contact details. Notification kinds `offer_received`, `offer_accepted`, `offer_declined`.

**Categories (revision `k7b5f2c96e41`).**

- `GET /api/categories` (public, `Cache-Control: public, max-age=120`): the tree of active main categories, each `{slug, label, icon, listing_count, children: [{slug, label, icon, applies_to, keywords[], listing_count}]}`. `listing_count` counts available listings and is cached for a minute.
- `category` on listings and needs is now a **subcategory slug**. Creating: it must exist, be active, be a subcategory and apply to that kind (a need-only category such as `late-night-snacks` is refused on a listing), else `422 "category: Choose a category from the list"`. The old codes (`BADMINTON`, ...) are still accepted and map to their subcategory. Responses return the slug.
- `?category=` on listings and needs: a subcategory matches itself, a **main category matches everything under it**, an old code still works, an unknown value is `422`.
- Admin: `GET /admin/categories` (all, hidden included, with listing and need counts), `POST /admin/categories` `{label, parent_id?, icon?, keywords?, applies_to?}`, `PATCH /admin/categories/{id}` `{label?, icon?, keywords?, applies_to?, is_active?, parent_id?, move?: "up"|"down"}` (the slug never changes; only a subcategory moves, and only under a main category), `POST /admin/categories/{id}/merge` `{into_id}` (moves its listings and needs, then hides it), `PATCH /admin/listings/{id}/category` and `PATCH /admin/needs/{id}/category` `{category}`. Every change is logged.

**Search (revision `l8c6a3d07f52`).** `GET /listings?search=&sort=relevance|newest|price_asc|price_desc`. Every typed word (at most 8, 40 characters each) must match. **Ranked** (PostgreSQL with `pg_trgm` and `search_vector`): prefix match in the weighted text, or similarity to the title or brand of at least 0.5 for words of 4 or more letters (so "yonx" finds "Yonex"), or a category keyword; singular and plural both match; ordered by text rank, title and brand similarity, a category bonus and a small recency term. **Basic** (SQLite, or no extension): case-insensitive contains on title, description, brand and place, plus category keywords, newest first. `sort` defaults to `relevance` with a search and `newest` without; `relevance` in basic mode is newest. An unknown `sort` is `422`. If the ranked query ever fails the endpoint answers with basic search. Needs and admin searches use the escaped basic matching (needs: title, description, place).

**Accounts (revision `j6a4e1b85d39`).**

- **No profile gate.** Role and joining date are optional. `UserResponse` adds `phone_edits_left`, `email_verified`, `has_password`, `avatar_url`, `digest_opt_in`; `profile_complete` only says whether role and joining date are filled in.
- **Phone, inline.** `POST /auth/register` no longer needs `phone`. `POST /listings` (form field `phone`), `POST /needs` and `POST /interests/listing/{id}` (JSON `phone`) accept a phone that is read only when the member has none: it is validated, saved with a `phone_history` row and reused afterwards. Missing: `422 "phone: ..."`. Used by another account: `409`. A request refused for any other reason saves no number.
- **`PATCH /users/me/phone` `{phone}`** → `{phone, edits_left}`. The first number is free; then two changes (`403` after that); the same number costs nothing; `409` if taken.
- **Confirmed email.** Posting and enquiring answer `403 "Confirm your email address first."` until confirmed (unless `REQUIRE_EMAIL_VERIFICATION=false`). `POST /auth/resend-verification` → `{sent, verified}` (`429` within a minute of the last code). `POST /auth/verify-email` `{code}` → `UserResponse`; a wrong or expired code is `422 "code: ..."`, and 5 wrong guesses burn the code.
- **Password reset.** `POST /auth/forgot-password` `{email}` always answers `200` with the same message. `POST /auth/reset-password` `{email, code, new_password}` → `200`, or `422 "code: ..."`. A reset or change signs out every token issued before it.
- **`POST /users/me/password`** `{current_password?, new_password}` → a fresh `TokenResponse`. The current password is required when one exists.
- **`POST /users/me/avatar`** (multipart `image`, same type, size and content checks as listing photos) and **`DELETE /users/me/avatar`** → `UserResponse`. Avatars appear as `owner_avatar_url` (listings), `interested_user_avatar_url` (enquiries), `other_avatar_url` (chat) and `user_avatar_url` (needs).
- **`PATCH /users/me`** also accepts `digest_opt_in`.
- **`POST /email/unsubscribe`** `{token}` → `200`, or `400` for a token we did not sign.

**Listings.** They never expire: `GET /listings`, `GET /listings/{id}` and enquiries ignore `expires_at`. `GET /listings?search=` matches every word (part of a word, any case) against title, description, brand, location and category synonyms; `%` and `_` are ordinary characters. Listings have an optional `brand` (60 characters). `GET /admin/listings?review=due` lists listings older than `LISTING_EXPIRY_DAYS`, oldest first, and every admin listing item has `review_due`.

**Idempotency.** `POST /listings`, `POST /needs`, `POST /interests/listing/{id}` and `POST /interests/{id}/messages` accept an optional `Idempotency-Key` header (16-64 letters, digits, `-`, `_`; also allowed by CORS). The same key from the same member answers with the first result (same status and body, nothing created again) for 24 hours. A request that failed frees its key. A key reused for a different action is `422`; a key whose first request is still running is `409` ("still being processed"); a replay whose item has since been removed is `409`. Requests without the header behave as before.

**Removal reasons.** `DELETE /listings/{id}` and `DELETE /needs/{id}` take an optional JSON body `{"reason": "OWNER_SOLD" | "OWNER_UNAVAILABLE" | "OWNER_MISTAKE" | "OWNER_DELETED"}` (none counts as `OWNER_DELETED`). `DELETE /admin/listings/{id}` and `DELETE /admin/needs/{id}` **require** `{"reason": "<3-200 characters>"}` (`422` otherwise); the owner gets a bell notice (`listing_removed_by_admin` / `need_removed_by_admin`, naming no admin), everyone with an open enquiry on a removed listing gets `enquiry_closed`, the listing's Cloudinary images are deleted (a Cloudinary failure is logged and does not block the removal), and the reason is added to the Admin log entry.

`POST /auth/login` answers `403` "Account is deactivated" for a deactivated account, but only when the password is right; a wrong password is still the generic `401`.

`GET /api/admin/removals?skip&limit(≤100)&kind=LISTING|NEED&reason=<code>&search=` → `{total, items[]}`, newest first. Each item: `id`, `kind`, `item_id`, `title`, `category`, `item_type`, `amount`, `owner_id`, `owner_name`, `removed_by_id`, `removed_by_name`, `reason`, `note`, `created_at`.

`GET /api/admin/audit-logs?skip&limit(≤100)` → `{total, items[]}`, newest first. Each item: `id`, `actor_id`, `actor_name` (`"System"` when the actor was deleted), `action`, `target_type`, `target_id`, `ip_address`, `details` (JSON string), `created_at`.

Audit entries are written through `log_admin_action`, which `flush`es in the same transaction as the change and **swallows its own errors** (logged only) so an audit failure never blocks an admin action.

---

## Rate limits

Defaults from `config.py`; window `RATE_LIMIT_WINDOW_SECONDS` = 60 s. Sliding window, in memory, **per API process**.

| Limiter | Env var | Default | Key | Applied to |
| --- | --- | --- | --- | --- |
| `login` | `RATE_LIMIT_LOGIN` | 10 | `login:<ip>` | `POST /auth/login` |
| `login-account` | `RATE_LIMIT_LOGIN` | 10 | `acct:<sha256(email)[:32]>` | `POST /auth/login` |
| `google` | `RATE_LIMIT_LOGIN` | 10 | `google:<ip>` | `POST /auth/google` |
| `register` | `RATE_LIMIT_REGISTER` | 5 | `register:<ip>` | `POST /auth/register` |
| `create` | `RATE_LIMIT_CREATE` | 10 | `create-listing:<ip>`, `create-need:<ip>`, `create-interest:<ip>` | the three create endpoints (separate bucket each) |
| `read` | `RATE_LIMIT_READ` | 120 | `read-listings:<ip>`, `read-needs:<ip>` | the two public list endpoints |
| `contact` | `RATE_LIMIT_CONTACT` | 20 | `contact:<ip>` | contact reveal |
| `admin` | `RATE_LIMIT_ADMIN` | 60 | `admin:<ip>` | all admin routes |
| `chat` | `RATE_LIMIT_CHAT` | 30 | `chat-send:user:<id>` | sending chat messages |
| `action` | `RATE_LIMIT_ACTION` | 30 | `<action>:user:<id>` (one bucket per action: `close-deal`, `still-available`, `received`, `edit-listing`, `mark-returned`, `report`, `block`, `notifications-read`, `notifications-delete`) | deal/enquiry state changes, reports, blocks, price edits, mark-read |
| `poll` | `RATE_LIMIT_POLL` | 90 | `chat-poll:user:<id>`, `notifications:user:<id>` | chat and bell polling (the SPA polls the chat every 4 s and the bell every 30 s) |

Not rate-limited: `/health`, `/auth/me`, the `/me` lists, listing/need detail, accept/reject, delete.

The client IP is `request.client.host`. Uvicorn runs with `--proxy-headers --forwarded-allow-ips '*'`, so behind Cloud Run this is the original caller IP from the forwarded headers.

## Response headers

Every response carries `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `X-Request-ID`. JSON routes also get a strict API CSP; `/api/auth*`, `/api/users/me*`, `/api/interests*`, `/api/notifications*`, `/api/admin*` get `Cache-Control: no-store`; HSTS is added when `HSTS_ENABLED=true`. Details in [Security](Security.md).
