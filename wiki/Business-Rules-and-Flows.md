# Business Rules & Flows

This page explains how the marketplace behaves from a user's point of view and where each rule is enforced.

## Actors

| Actor | How they get there | Can do |
| --- | --- | --- |
| Visitor | no account | Browse listings and needs, view details |
| Member | registers with an allowed email domain | Everything a visitor can, plus post listings/needs, send enquiries, accept or decline enquiries on their items and chat with the people they accept, close deals, change the price of or delete their own items, report or block someone in a chat, and see their notification bell |
| Admin | `is_admin = true` (set in the DB for the first one, then by another admin) | Everything a member can, plus the admin console: user activation/admin rights, listing status/removal, need removal, audit log |
| Deactivated member | an admin sets `is_active = false` | Nothing – every protected API call returns `403` |

## Registration and sign-in

```mermaid
flowchart TD
    A[Submit register form] --> B{Email domain allowed?}
    B -- no --> X1[400 domain error]
    B -- yes --> C{Email or phone already used?}
    C -- yes --> X2[409 conflict]
    C -- no --> D[Create user: Argon2id hash, is_admin=false, is_active=true]
    D --> E[SPA auto-logs in with the same credentials]
    E --> F[JWT stored in localStorage as infy_token]
    F --> G[Navigate to /listings]
```

- The allowed-domain list is a **configuration switch** (`ALLOWED_EMAIL_DOMAINS`), defaulting to Gmail. Despite the community being Infosys-specific, the default does not restrict to a corporate domain.
- **Sign in with Google** (optional, when `GOOGLE_CLIENT_ID` is set) creates an account on first use with only a name and an email. The user is sent to `/complete-profile` for phone, role and joining date; until that is saved they can browse but cannot post items or requests or send enquiries. Later they can change role and joining date from the profile page. Name, email and phone cannot be changed.
- **Phone numbers** are Indian mobiles only. ASCII spaces, hyphens and a leading `+91` are stripped (a tab, no-break space or look-alike hyphen is refused, not removed), and what is left must match `^[6-9][0-9]{9}$` (ASCII digits). The bare 10 digits are stored. The SPA and the API apply the same rule; the API is authoritative. Numbers already stored from before this rule are not re-checked.
- **Typed text, names, amounts and dates** follow one rule on both sides (`src/utils/validate.js`, checked by `scripts/checks/validate.check.mjs`; `backend/tests/test_api_input_edges.py`). Spaces and invisible format characters (zero-width space, ZWJ/ZWNJ, BOM) at either end are removed and never count towards a required field or a minimum length, so a title of only `U+200B` is blank; ZWJ/ZWNJ inside a word are kept. Names may use initials without spaces ("K.Ramesh") and ZWJ/ZWNJ between letters; digits, other symbols and link-like text ("x.com", "www") are refused. Prices and budgets are whole rupees in ASCII digits ("500.00" and "५००" are refused). The joining date must be a real calendar day and not in the future, at sign-up too.
- A successful registration queues a **welcome email** to the new address (Google sign-up does not).
- There is no email verification, password reset, password change or account deletion. (The README lists these as unsupported.)
- Login failures are indistinguishable between "unknown email" and "wrong password" and are rate limited per IP and per account.

## Listing types

| Type | Price rules | Meaning |
| --- | --- | --- |
| `SELL` | `price > 0` required | Item for sale |
| `RENT` | `price > 0` required; `price_unit` defaults to `day` (UI offers `day`/`week`/`month`/`hour`) | Item for rent |
| `LEND` | forced to `0`, unit cleared | Free to borrow |
| `GIVEAWAY` | forced to `0`, unit cleared | Free to take |

Needs use `BUY`, `RENT` or `BORROW`, with a free-text `duration`, an optional `budget`, and a location.

## Listing lifecycle

1. **Create** – validated, duplicate-guarded (60 s), saved as `ACTIVE` with `expires_at = created_at + 30 days`; images uploaded to Cloudinary.
2. **Visible** – appears in `GET /listings` while `status == ACTIVE`. Listings never expire on their own.
3. **Change status** – an owner no longer sets the status by hand. Closing a deal makes the item **Sold** (sell, giveaway) or **Lent out** (rent, lend); **Mark returned** makes a lent-out item **Available** again. Admins can still set any status through the admin API. Non-`ACTIVE` listings disappear from search but remain retrievable by ID.
3a. **Edit** – the **price is the only thing an owner can change**, and only on an Available sell or rent item. Everything else is locked so people who already enquired are not misled. People chatting with the owner get an in-app notice of the new price.
4. **Review** – nothing removes a listing automatically. One older than `LISTING_EXPIRY_DAYS` shows in the admin "Due for review" filter, and only its owner or an admin deletes it.
5. **Delete** – owner (API + "My items" page) or admin. Enquiries and their chat messages are removed with it. When the *owner* deletes, everyone with a pending or chatting enquiry, or who is borrowing it, is first told in the app that it was removed. An admin delete and the expiry cleanup send no such notice.

There is no "renew/extend" operation: to keep an item listed beyond 30 days the owner must post it again.

Needs follow the same pattern (30-day expiry, search shows only `ACTIVE`), but owners can neither edit nor delete them from the UI, and the `FULFILLED`/`CLOSED` statuses have no setter in the API.

## Enquiry → chat → deal flow

Statuses people see: an item is **Available** or **Sold** (**Lent out** for rent/lend); an enquiry is **Pending**, **Chatting**, **Declined** or **Closed** (stored as `PENDING`, `ACCEPTED`, `REJECTED`, `CLOSED`).

```mermaid
sequenceDiagram
    participant B as Buyer
    participant API
    participant O as Owner

    B->>API: POST /interests/listing/{id} {message?}
    API-->>O: bell notification + enquiry email (admin alert only if ADMIN_ENQUIRY_ALERTS)
    alt owner declines (one tap)
        O->>API: PATCH /interests/{id}/reject {reply?}
        API-->>B: bell notification (with the reply)
    else owner accepts
        O->>API: PATCH /interests/{id}/accept
        API-->>B: bell notification
        Note over B,O: Chat opens; phone/email can be revealed to both
        B->>API: POST /interests/{id}/messages
        O->>API: POST /interests/{id}/close-deal
        Note right of API: Item Sold / Lent out; every other open enquiry Closed and told it is gone
        B->>API: POST /interests/{id}/received {received} (optional)
        O->>API: POST /listings/{id}/mark-returned (rent/lend only)
    end
```

- **Accept opens a chat and keeps the item Available.** The owner can accept several enquiries at once and chat with all of them.
- **Decline is one tap**, with an optional one-line quick reply that is shown to the buyer.
- **Close deal** sits in every chat as "Close deal with [name]" (worded Sold / Rented to / Lent to / Given to). Confirming sets the item to Sold or Lent out, closes every other pending or chatting enquiry, and tells those buyers it is no longer available.
- **Mark returned** (rent/lend) puts the item back to Available and ends the borrower's chat.
- **"Did you get it?"** asks the buyer Yes/No after a deal closes. It is optional and blocks nothing; the owner is told the answer.
- **Reminder:** a chat with no activity for 48 hours gets one in-app reminder to the owner (*Close deal* / *Still available*). Any new message or *Still available* re-arms it. A **pending** enquiry nobody answers for 7 days closes and the buyer is told.
- **Contact privacy:** emails and phone numbers are never part of listing, interest, chat or notification payloads. The only route that returns them is `GET /interests/{id}/contact`, for a chatting enquiry and for the deal winner, to the owner or the interested user only. The one deliberate exception is outside the API: the admin alert email for an enquiry contains the enquirer's email so the admin can reply.
- **One enquiry per user per listing**, enforced both in code (`409`) and by a unique constraint. A pending, chatting or declined enquiry stays final (a decline is the owner's explicit no). A **closed** one (the deal went to someone else, it expired after 7 days, or the item was returned) is **reopened** as a fresh pending enquiry when that person enquires again, as long as the item is Available: the same row is reused, its 7-day clock restarts and the owner is notified and the admin alerted again.
- **Chat safety:** either person can report the other (admins read reports under *Admin → Reports*) and block them. A block silences all messages between the two accounts in both directions without saying who blocked whom, stops the blocked person from sending new enquiries, stops an earlier enquiry or offer between them from being accepted, and takes contact details away from both sides until it is lifted.
- A buyer sees their enquiries under "sent" with the item title, image, status and any decline reply; owners see them under "received". Both show an unread-message badge and an *Open chat* link.

## Notifications and email

The **bell** in the header polls every 30 seconds and shows an unread count (hidden at 0). The panel shows the latest 20, grouped under New and Earlier; each row shows who did what, the listing or a plain-text message preview, and a relative time (full date on hover). Tapping a row marks it read, opens the chat, the enquiries page or the listing, and closes the panel; × deletes one, and "Clear all" (after "Clear all? Yes / No") deletes them all. Notifications expire after 30 days and are then deleted by the daily cleanup. Kinds: new enquiry, accepted, declined, closed-out, expired, deal closed, new message (once per unread run), price changed, item returned, item removed, buyer's answer, quiet-chat reminder.

**Email** is deliberately small: a welcome email at registration and, only when `ADMIN_ENQUIRY_ALERTS` is on (off by default), an alert to `ADMIN_EMAIL` for each enquiry. Sellers and buyers are told of everything else through the bell only. A failed send is stored for an admin to retry or discard (*Admin → Failed emails*).

## Activity dashboard

`GET /users/me/summary` powers the profile cards: listings I posted, needs I posted, interests I sent, requests I received, and how many of those are still pending. The sidebar (`AppShell`) links to My profile, My items, My requests, Enquiries (and Admin for admins); the same links are in the account menu so they are reachable on phones.

## Moderation and audit

Admins can:

| Action | Endpoint | Audit `action` |
| --- | --- | --- |
| Deactivate/reactivate a user | `PATCH /admin/users/{id}` `{is_active}` | `UPDATE_USER` |
| Promote/demote an admin | `PATCH /admin/users/{id}` `{is_admin}` | `UPDATE_USER` |
| Change a listing's status | `PATCH /admin/listings/{id}/status?status=…` | `UPDATE_LISTING_STATUS` |
| Pin / unpin a listing on the Home hero | `POST` / `DELETE /admin/listings/{id}/pin` | `PIN_LISTING_HERO` / `UNPIN_LISTING_HERO` |
| Delete a listing | `DELETE /admin/listings/{id}` | `DELETE_LISTING` |
| Delete a need | `DELETE /admin/needs/{id}` | `DELETE_NEED` |

Safeguards: an admin cannot remove their own admin flag; no-op user updates are not logged; each log row stores actor, IP, target and a JSON details blob (e.g. before/after values, the listing title, the user's email). Deactivating a user takes effect on their next request because `get_current_user` reads `is_active` from the database every time.

**Home hero pins.** The two cards beside the Home headline show the listings an admin pinned (Admin → Listings → Pin to Home), earliest pin first; any free slot falls back to the newest listing with a photo. Only an active listing with a photo can be pinned. With two pinned, pinning a third asks the admin which one it replaces; nothing is replaced automatically. A pin on a listing that is sold, rented, made unavailable or removed stops showing and frees its slot.

Deactivation does **not** hide the user's existing listings from search; remove or change the status of those separately.

## Duplicate-submission protection

Both listing and need creation look for an identical record from the same user in the last `DUPLICATE_SUBMISSION_WINDOW_SECONDS` (60) and, if found, return it instead of inserting again. This guards against double-clicks and retries. The frontend adds its own guard (`submitLock` ref + disabled button + `AbortController`).

## Limits at a glance

| Item | Limit | Source |
| --- | --- | --- |
| Images per listing | 5 | `MAX_IMAGES_PER_LISTING` |
| Image size | 5 MB each | `MAX_IMAGE_SIZE_MB` |
| Image formats | JPEG, PNG, WebP (content type **and** magic bytes); stored as WebP | `cloudinary.py` |
| Image width | at least 600 px; shrunk to 1200 px | `MIN_IMAGE_WIDTH`, `MAX_IMAGE_WIDTH` |
| Listing/need lifetime | 30 days | `LISTING_EXPIRY_DAYS` |
| Title | 2–150 chars | schemas/forms |
| Pickup area | one of the admin-managed areas; optional block 1–100 where the area has blocks | `pickup_areas`, `routers/listings.py` |
| Request location (needs) | 2–100 chars, free text | schemas/forms |
| Description | 2–2000 chars | schemas/forms |
| Interest message | ≤ 500 chars | `InterestCreate` |
| Decline reply | ≤ 200 chars | `InterestDecline` |
| Chat message | 1–1000 chars | `MessageCreate` |
| Report reason | 5–500 chars | `ReportCreate` |
| Price after posting | 1 – 10 000 000 | `ListingUpdate` |
| Unanswered pending enquiry | closes after 7 days | `PENDING_ENQUIRY_EXPIRY_DAYS` |
| Quiet chat | one reminder after 48 hours | `CHAT_INACTIVITY_REMINDER_HOURS` |
| Token lifetime | 7 days | `ACCESS_TOKEN_EXPIRE_MINUTES=10080` |
| Public page size | default 20, max 100 | routers |

## Accounts, phone and email (revision `j6a4e1b85d39`)

- **Sign-up asks for less.** Name, email, password, role and joining date. No phone. Google sign-up needs nothing more: there is no "complete your profile" step, and role and joining date can be added from the profile at any time.
- **Phone with the first post.** The first listing, need or enquiry shows a phone field. The number is saved (not verified) and never asked for again. From the profile it can be changed twice; every change is kept in `phone_history`.
- **Confirm the email before posting.** A password account confirms its address with a 6-digit code before its first post or enquiry. The code is sent when the member asks for it, works for 10 minutes and burns after 5 wrong guesses. Google accounts and members from before this release are already confirmed.
- **Forgotten password.** Email, then the code and a new password on the same page. Nothing secret is in the address bar. The answer never says whether an address has an account. Every other session is signed out.
- **Listings never expire.** A listing stays until its owner or an admin removes it. Listings older than `LISTING_EXPIRY_DAYS` appear in the admin "Due for review" filter. Needs still expire after `NEED_EXPIRY_DAYS`.
- **Emails between members.** The listing owner is emailed about a new enquiry; the buyer when it is accepted or declined; either person for the first unread chat message (the same throttle as the bell). These emails never contain an email address, a phone number or chat text. The admin alert is opt-in: it is sent only when `ADMIN_ENQUIRY_ALERTS` is on (default off) and `ADMIN_EMAIL` is set. A failed member email is stored for an admin and never stops the action.
- **Daily digest.** Off until `DIGEST_ENABLED` is set and a scheduled job runs `python -m app.run_digest`. It goes at most once a day to members who kept it on, confirmed their email and were seen in the last 30 days, and only when someone else posted something new. The email has an unsubscribe link; the profile has a switch.
- **Search.** Every word must match the title, description, brand, pickup place or a category keyword ("tt" finds table tennis bats). With PostgreSQL results are ranked (a title or brand match beats a description match), small typos and plurals match, and the listings page has sort chips. An empty result says "No results." and offers "Post a need for it", which opens the need form with the search text as the title.
- **Profile photo.** Optional. Cropped to a small square; shown next to the member's name.

## Offers, reports and your own data

- **"I have this".** On a need card, a member offers one of their own available listings, with an optional short message. The need's owner sees it on the Enquiries page (and in the bell and by email) and accepts or declines. Accepting opens the usual chat on that listing, where both can see each other's contact details, as with any accepted enquiry. A pending offer shows no contact details. Offers disappear with the need or the listing.
- **Report this listing.** A confirmed member can report someone else's listing with a short reason, once while a report of theirs is open. Admins see open reports first in Admin → Reports, remove the listing from the Listings tab if needed, and resolve or dismiss the report with a note. The report keeps the listing's title if the listing is removed.
- **My data.** Profile → Your data: download a copy of what you put on the site, or delete the account (password, or an emailed code for Google accounts, plus a tick). Deleting removes your listings, needs, enquiries, messages, photos and notifications, tells people waiting on your listings, and leaves anonymous records (removals, the Admin log). The only remaining admin cannot delete their account.
- **Needs can be deleted** from My needs with a reason (I found it, I no longer need it, posted by mistake, another reason).

## Categories and browsing

- **A store, not a list.** Seven main categories (Sports, Electronics, Jewellery & accessories, Clothing & footwear, Food & supplements, Books & stationery, Other), each with about 10 to 20 subcategories and an "Other ..." one. Members always post in a subcategory. An admin adds, renames, re-icons, reorders, hides or merges categories from Admin → Categories; a category with listings is never deleted. Add a main category only when there are enough listings to justify it.
- **Not allowed on campus:** kitchen goods and appliances (so there is no such category), alcohol, medicines, weapons, counterfeit goods, and opened, home-cooked or perishable food. A notice on the posting form says so. Packaged food and supplements must be sealed and unexpired.
- **Late-night snacks** is a category for needs only ("need a snack at 11 pm").
- **Posting a category.** While the title is typed the form suggests up to three categories as one-tap chips (matched against category names and keywords); "Something else" opens a searchable picker with recently used and popular categories. The choice reads "Electronics › Laptops".
- **Browsing.** Always-visible chips: main categories, then the subcategories that have listings (with counts), type, condition, price presets, pickup area, and sort. Each applies on tap and goes into the address bar. There are no dropdowns and no "Show results" button.
- **Existing listings** were moved from the old nine codes to the closest subcategory; an admin can correct any single listing or need ("Category" button). Owners cannot change a category after posting.
