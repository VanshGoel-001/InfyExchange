# Known Limitations & Gaps

Findings from reading the code and docs for this wiki. Each item is marked **Verified** (directly observable in the source) or **Inference / verify** (a conclusion that depends on platform behaviour or on settings outside the repository). None of these were changed as part of writing the wiki.

## Product limitations (documented by the README or visible in the UI)

| Limitation | Detail |
| --- | --- |
| Name and email are fixed | Password change, reset, phone changes, photo and account deletion exist. Email and name cannot be changed (delete and re-register) |
| Phone numbers are not verified | The email is confirmed with a code before posting; the phone is collected but never checked, so someone can hold a number they do not own (only an admin database edit frees it) |
| Needs have no response workflow | Need cards are display-only (the non-functional "I can help" button was removed). The API has no endpoint for responding to a need, and contact details are only ever revealed for accepted listing enquiries. The UI points helpers to "post it as an item" |
| Needs cannot be edited | A member can delete a need from **My needs**, but there is no edit. `FULFILLED`/`CLOSED` statuses are unreachable |
| Listings never expire | Nothing is removed on its own, so database and Cloudinary storage only grow. Admins review old listings in "Due for review" |
| Owners can edit only the price | By design: everything else is locked once posted. To change anything else, delete and repost |
| The daily digest is off by default | Members are emailed about enquiries, replies and the first unread message. The digest needs `DIGEST_ENABLED` and a scheduled job, neither of which is set up |
| Chat is polled, not pushed | The open chat asks every 4 s (the bell every 30 s). Fine at this scale; many simultaneous chats would need WebSockets and shared state. No attachments, and messages cannot be edited or deleted |
| Some removals are silent for enquirers | An admin deleting a listing now tells the owner (with the reason) and everyone with an open enquiry. The expiry cleanup and deactivating a member still remove enquiries without telling the people in them |
| Gmail-only registration by default | Configurable via `ALLOWED_EMAIL_DOMAINS` |

## Correctness and robustness issues (Verified in code)

| # | Issue | Where | Impact |
| --- | --- | --- | --- |
| 5 | **Non-active listings are publicly readable by ID** | `get_listing_detail` only hides *expired ACTIVE* rows | `SOLD`/`RENTED`/`UNAVAILABLE` (including admin-unlisted) listings remain visible to anyone who knows the ID |
| 7 | **Duplicate-guard returns `201` with the existing record** | `create_listing`, `create_need` | Harmless but surprising; clients cannot tell a replay from a new record |
| 8 | **Registration reveals whether an email/phone exists** (`409` messages) | `routers/auth.py` | Account enumeration; mitigated only by the 5/min/IP limit |
| 10 | **Naive UTC timestamps via `datetime.utcnow()`** | models, routers, cleanup | Deprecated since Python 3.12 (warnings are filtered in `pytest.ini`); API output has no timezone designator |
| 11 | **Unreachable enum values** | `NeedStatus.FULFILLED`/`CLOSED` can never be set through the API | Cosmetic |
| 12 | **Admin status change takes `status` as a query parameter** | `change_listing_status` | Works (the SPA does it) but unusual for a `PATCH`; the status shows in access logs |

## Security and scaling caveats

| Topic | Detail |
| --- | --- |
| JWT in `localStorage` | Any XSS would expose tokens; tokens are valid up to 7 days with no revocation, refresh or logout endpoint (documented in the threat model) |
| CSP is report-only | `CSP_ENFORCE = false`; no `report-uri`/`report-to`, so violations are only visible in the browser console of whoever triggers them |
| Site and API release separately | Pages and Cloud Run deploy independently, so the live site can be newer than the live API (as on 2026-12-09: 32 site calls had no route). The site falls back only for categories (a built-in list of the old fixed codes); everything else an older API lacks fails: facets, food courts, offers, email codes, password reset and change, photos, data download and account deletion, and sign-up while the API still requires a phone. `live-api-contract.yml` reports the gap; it does not prevent it |
| In-memory rate limits | Per process, reset on restart, not shared across up to 3 instances (documented). Public detail endpoints and `/auth/me` are unlimited |
| **Possible rate-limit/IP spoofing** — *Inference / verify; the owner's `X-Forwarded-For` test is still pending* | The container starts Uvicorn with `--proxy-headers --forwarded-allow-ips '*'`. With `*` Uvicorn trusts every `X-Forwarded-For` hop, and as far as I recall it then uses the **first (client-supplied) entry** as `request.client.host`. If so, a caller can rotate fake addresses to evade per-IP limits and falsify the IP stored in `audit_logs`/security logs. The per-account login limiter is unaffected. Verify against the deployed service and Uvicorn's current behaviour, and consider trusting only Google's front end or deriving the IP from the right-most forwarded entry |
| **HSTS not yet on the live API** | Live `GET /health` carried no `Strict-Transport-Security` header on 2026-11-12, 2026-12-09 and 2026-12-10, the last on revision `00017` (`b3f02af`), which supports it, so `HSTS_ENABLED=true` is not set on the service. Set it and confirm the header ([Operations](Operations-and-Troubleshooting.md#live-deployment-snapshot)). The site's `_headers` keeps HSTS as a commented-out template (the `.dev` domain is HSTS-preloaded in browsers anyway) |
| Missing `/assets/*` files answer with the app page | Cloudflare Pages serves `index.html` with `200` for any path it has no file for, including a removed `/assets/*.js` chunk. A tab left open across a deploy then gets HTML for a script; the app shows its "Reloading usually fixes it" error screen (checked 2026-12-09). A real `404` needs a Pages Function or a `404.html` (which would also turn every deep link into a `404`); not done |
| No MFA, no account lockout, no breached-password check | Passwords only need a letter and a digit |
| No malware scanning or moderation of uploaded images | Documented |
| Background jobs inside web instances | A Cloud Run Job (`infyexchange-cleanup`) exists for the cleanup; its Scheduler trigger and image update are the owner's steps ([Operations](Operations-and-Troubleshooting.md#scheduled-jobs-cloud-run-jobs-and-cloud-scheduler)). Until then the expiry cleanup (daily) and the enquiry maintenance job (hourly: 7-day pending expiry, 48-hour reminder) run in each instance's lifespan. With request-based CPU allocation or scale-to-zero they may not run on schedule, so reminders and expiries slip (*Inference*). `run_cleanup.py` runs both once; prefer a scheduled job for it. On PostgreSQL the maintenance job takes an advisory lock so several instances do not duplicate reminders; that branch cannot be tested on SQLite |
| **Startup migrations and background jobs run in every environment** | `main.py` lifespan | `ENVIRONMENT=production` only makes a *failed* migration fatal. A developer machine whose `backend/.env` holds the production URLs applies migrations and runs the cleanup and maintenance jobs against production on every start, and `uvicorn --reload` repeats that on each saved `.py` file. Keep production URLs out of `.env`; consider an opt-in setting for migrations and jobs outside production |
| Unconfirmed sign-ups | Anyone can register an address they do not own, which triggers a welcome email to it (limited by the register limit). Such an account cannot post or enquire until the address is confirmed |
| Audit coverage | Only admin actions are audited (now including retrying or discarding a failed email). Removed listings and needs are recorded separately in `removals` (who, when, why; kept 90 days). Deal closures, interest decisions, reports, blocks and contact reveals are not recorded in `audit_logs` (some appear in logs) |
| Pages deployment branch | Cloudflare Pages deploys from Git. If the project's production branch is not the deploy branch, a push is only a *preview* deployment (*Inference / verify in the Pages project*) |
| Sync SQLAlchemy in threadpool | Fine at this scale; heavy traffic would need tuning of pools and thread limits |

## Documentation inconsistencies

| Where | Problem |
| --- | --- |
| [backend/.env.example](../backend/.env.example) | Default `CORS_ORIGINS=http://localhost:4200` doesn't match Vite's port 5173 (harmless because of the proxy) |
| Repository meta | `CONTRIBUTING.md`, `SECURITY.md` and the issue/PR templates exist. There is deliberately no `LICENSE` (all rights reserved). Private vulnerability reporting still has to be switched on in GitHub |
| Tests | No frontend tests; backend tests don't cover listing creation with images, interests lifecycle transitions beyond contact access, needs endpoints, admin mutations/audit logging, cleanup, or migrations |

## Suggested priorities

1. Deploy the unpushed release: until it ships, the live code still expires listings after 30 days and the cleanup deletes them.
2. Confirm production emails really arrive (CPU is throttled and the service can scale to zero, so background sends may stall), and verify a sending domain in Brevo so mail stops landing in spam.
3. Verify client-IP derivation behind Cloud Run (the `X-Forwarded-For` test) and fix it only if the fake address is logged.
4. The frontend is being redesigned, which absorbs the remaining findings of the earlier frontend audit (the two high ones are already fixed).
5. Enforce the SPA CSP after burn-in; consider shorter-lived tokens with refresh.
6. Release 2 of categories (drop the old enum columns), then add tests for the gaps above.

## Categories and search (added)

| Item | Detail |
| --- | --- |
| Old enum columns are still written | `listings.category` and `needs.category` stay for the previous release during a rollout; a later, separate release drops them and the `listingcategory` type |
| Old listings were mapped by code | An old BADMINTON listing went to "Badminton rackets" even if it is shuttlecocks. Admins correct single listings; owners cannot |
| Counts are cached for a minute | The number next to a shelf can lag a posted listing by up to 60 seconds in each process |
| Ranked search needs PostgreSQL features | Without `pg_trgm` (or if the migration was refused) the basic search is used. Weights and the 0.5 similarity threshold are a first guess and need tuning on real listings. No Hindi or Hinglish handling |
| The automated tests do not run ranked search | They run on SQLite. The ranked query is compiled to SQL in tests and was checked by hand on a scratch PostgreSQL database |
| Kitchen goods are only a notice | There is no automatic check; reports and admins handle breaches |

## Offers, reports and account deletion (added)

| Item | Detail |
| --- | --- |
| Offers cannot be withdrawn | An offerer cannot cancel a pending offer (it disappears with the listing or the need) |
| Listing reports have no reporter notification | Reporters are not told how their report was decided |
| Reports are not rate-limited per listing | A listing can collect many reports from different members; admins see them individually |
| Account deletion is immediate | There is no grace period or undo. Chat messages the member wrote are deleted along with the conversation, which also removes them for the other person |
| Orphaned Cloudinary files | If Cloudinary is down during deletion the account is still deleted and the files are logged for clean-up |
