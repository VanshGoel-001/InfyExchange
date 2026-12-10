# CLAUDE.md

Guidance for AI assistants working in this repo. Short on purpose: the code and `wiki/` are the source of truth; this file is the rules of engagement.

**InfyExchange** – a marketplace for Infosys Mysore trainees (sell / rent / lend / give away, plus "needs"). React SPA → FastAPI API → Postgres, with Cloudinary for images.

**It is live.** Web: <https://infyexchange.pages.dev/> (Cloudflare Pages). API: Google Cloud Run. DB: Neon. Treat every change as one that real users will receive.

> **Scope note.** A `CLAUDE.md` in a parent directory (`d:\Asus\`) belongs to a different project (`fraud_hunter_env`, an OpenEnv hackathon). Ignore it here. In *this* repo, `docs/security/` and `wiki/` **are** authoritative and should be read and kept current.

---

## How to work (read this first)

These four habits matter more than any rule below.

**1. Think before coding.** State your assumptions. If a request has two plausible readings, or something looks wrong, say so and ask – don't silently pick one. If a simpler approach exists, propose it. Read the relevant code *before* proposing a change; don't pattern-match from how "a typical FastAPI app" works.

**2. Simplicity first.** Write the least code that solves the stated problem. No speculative features, abstractions for single use, config knobs nobody asked for, or error handling for impossible states. If 200 lines could be 50, write 50. This codebase deliberately has no repository layer, no state library, no CSS framework – don't introduce one to solve a local problem.

**3. Surgical changes.** Touch only what the task requires. Match the surrounding style, even where you'd do it differently. Don't reformat, rename, or "improve" adjacent code. Clean up only the mess *your* change creates (unused imports you left behind). If you notice unrelated problems, mention them – don't fix them in the same diff. Every changed line should trace to the request.

**4. Goal-driven execution.** Turn the task into a verifiable outcome, then loop until it's verified:
- "Fix the bug" → write a failing test that reproduces it, then make it pass.
- "Add validation" → tests for the invalid inputs, then the code.
- "Refactor X" → tests pass before and after.
For multi-step work, state a short plan with a check per step. Don't claim "done" without running the check; if you couldn't run something, say so plainly.

---

## Commands

Backend (run **from `backend/`** – `.env` and `alembic.ini` resolve relative to the working directory):

```powershell
pip install -r requirements-dev.txt        # runtime + test/security tooling (prod image uses requirements.txt only)
docker compose up -d                       # local Postgres 17 on 127.0.0.1:5432
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
python -m pytest -q                        # ~790 tests, ~7 min; SQLite, no Docker needed. Pass DATABASE_URL_UNPOOLED="" so tests never touch the .env database
python -m bandit -r app -q
python -m pip_audit -r requirements.txt --progress-spinner off
alembic revision --autogenerate -m "msg"  # then REVIEW the file
python -m app.run_cleanup                  # one-shot expiry cleanup
```

Frontend (repo root):

```powershell
npm ci
npm run dev          # http://127.0.0.1:5173, proxies /api -> :8000
npm run build        # must pass; also generates dist/_headers
```

Other: `python scripts/security/openapi_diff.py` (offered-vs-consumed API routes), `scripts/security/zap-api-scan.ps1` (staging only).

There is no frontend test runner or linter. **Before saying a change works:** backend changes → `pytest` (+ `bandit` if you touched security code); frontend changes → `npm run build` and, for UI behaviour, actually run it in the browser.

---

## Map

```
src/                 React 19 + Vite 8. pages/ (screens) · components/ · hooks/useForm.js · context/AuthContext.jsx · services/api.js · utils/ (labels.js = enum to text, validate.js = form rules, filters.js)
backend/app/         routers/ (HTTP + business rules) · models/ · schemas/ · services/ · dependencies.py · middleware.py · config.py · main.py
backend/alembic/     fifteen revisions: ee1edd3df3f3 -> b7c41d9e5a20 -> c3a8f1d27b64 (enquiry flow, chat, bell) -> d5b2e9a14c70 (failed emails) -> e7a3c1d94b52 (pickup areas) -> f2c9a6b17d34 (notification fields) -> h4e2c9f63b17 (notification expiry) -> i5f3d0a74c28 (idempotency keys, removal record) -> j6a4e1b85d39 (accounts: phone history, email codes, digest, avatars, brand) -> k7b5f2c96e41 (categories table) -> l8c6a3d07f52 (ranked search, PostgreSQL only) -> m9d7b4e18a63 (listing reports, need offers) -> n0e8c5f29b74 (Drinks subcategory, data only) -> o1f9d6a30c85 (food courts) -> p2a0e7b41d96 (hero pins)
backend/tests/       conftest.py swaps in SQLite and disables the lifespan; tests/support.py = builders. New tests carry TC-/AC-/T ids in docstrings
test.md              Test plan (generated tables mirror those docstrings; derived baseline, not approved)
docs/security/       threat model, runbook, pipeline, asset inventory, acceptance criteria, test plan
wiki/                Detailed guide: start at wiki/Home.md
.github/workflows/   ci.yml · cloud-run-deploy.yml · pages-deploy.yml
```

Where to look for what: endpoints & rules → `wiki/API-Reference.md`; tables → `wiki/Data-Model.md`; flows → `wiki/Business-Rules-and-Flows.md`; env vars → `wiki/Configuration-Reference.md`; known bugs → `wiki/Known-Limitations-and-Gaps.md`.

---

## Invariants – do not break these

**Security**
- Every non-public route uses `Depends(get_current_user)`; admin routes inherit `get_current_admin` from the admin router. Ownership is checked explicitly (`owner_id != current_user.id → 403`). New write/reveal endpoints get a rate-limit bucket.
- **Contact details (email/phone) leave the API only via `GET /interests/{id}/contact`**, only for a chatting (`ACCEPTED`) enquiry or the deal winner, only to the listing owner or the interested user, and not while either has blocked the other. Never add them to listing/interest/need/chat/notification payloads. The one exception is outside the API: the admin enquiry alert email, which is opt-in (`ADMIN_ENQUIRY_ALERTS`, off by default), carries the enquirer's address (reply-to), by decision.
- Never log or return passwords, tokens, DB URLs, Cloudinary secrets, or stack traces. Error `detail` strings are user-facing – keep them generic for server faults.
- JWT decoding keeps the algorithm pinned; password hashing stays Argon2id. CORS origins stay an explicit list – never `*`.
- Admin mutations call `log_admin_action(...)` before `db.commit()`.
- One-time codes (`services/email_codes.py`) are stored only as a keyed hash, expire in minutes, burn after 5 wrong guesses, and their emails are never written to `failed_emails`. A password change or reset sets `pwd_changed_at`; tokens issued before it are refused.
- Emails between members (enquiry, accepted, declined, new message, digest) never contain an email address, a phone number or chat text.
- Listings never expire or get deleted automatically: only the owner or an admin removes one. Needs still expire (`NEED_EXPIRY_DAYS`).
- Google sign-in (`POST /auth/google`) verifies the ID token server-side (RS256 pinned, audience, issuer, `email_verified`) and **never auto-merges** with an existing password account. There is no profile gate: role and joining date are optional. Posting and enquiring need a confirmed email (`require_verified_email`; Google accounts start confirmed, others confirm with an emailed 6-digit code) and a phone number, which is collected inline with the first post or enquiry (`services/phone.py`, never verified, two changes).
- Secrets live in Google Secret Manager / local `.env` (git-ignored). Never commit `.env`, tokens, or connection strings; never put secrets in `VITE_*` (they're public).
- Uploads: keep the type + size + magic-byte checks; images are 5 max, 5 MB each.

**Data**
- Schema changes go through an Alembic migration that stays **backward-compatible with the previous Cloud Run revision** (old code runs against the new schema during rollout). No drop/rename in the same release as the code change. Enum additions need an explicit `ALTER TYPE` – autogenerate misses them.
- Production runs migrations at startup under an advisory lock and aborts if they fail. Test a migration against real Postgres, not just SQLite.
- Timestamps are naive UTC (`datetime.utcnow()`); keep that consistent rather than mixing in aware datetimes.

**Frontend**
- `VITE_API_BASE_URL` must end in `/api` with no trailing slash (build enforces it) and is baked in at build time.
- Render user content through React only (no `dangerouslySetInnerHTML`). The JWT is in `localStorage`, so XSS is the main threat.
- Never turn a failed or empty fetch into `0`, `[]` or sample values. Load through `useLoad` / `safe()`, tell loading, empty and failed apart, and word failures only through `utils/messages.js` (`InlineError`, one line plus one action). Writes keep what the person typed.
- **Categories are data, not an enum.** A listing or need belongs to a *subcategory* (`categories` table, two levels, slug never changes). The old `category` enum columns are still written (from the subcategory's legacy code, `OTHER` otherwise) so the previous release keeps working; they are dropped in a later, separate release. Member screens use `src/utils/categories.js` (never a hard-coded list) and show line icons, never emoji. Kitchen goods are not allowed on campus, so there is no such category.
- **Offers against needs** never reveal contact details: a `need_offers` row is only an offer. Accepting one opens a normal accepted enquiry (the need's owner is the interested person), and contact details then flow only through `GET /interests/{id}/contact` as always.
- **Deleting an account** (`services/account_data.py`) deletes row by row in code, not through ON DELETE rules (SQLite does not enforce them); records that outlive the member (removals, the Admin log, listing reports on others' listings) keep no link to them. The downloadable copy never contains another member's name, email, phone or words. Test deletions on a real PostgreSQL scratch database.
- **Search** has two paths in `app/utils/search.py`: ranked (PostgreSQL with `pg_trgm` and `listings.search_vector`) and basic (SQLite and any database without them). A failure in the ranked query must answer with basic search, never a 500. Test the ranked path against a real PostgreSQL scratch database, not only SQLite.
- **Member screens avoid dropdowns:** up to six choices are chips, longer lists use the searchable picker, filters apply on tap. Browse follows the redesign: a filter rail on desktop and a bottom sheet below 1024 px that applies with one button. Native `<select>` stays in admin tools only.
- Posting a listing or need, sending an enquiry and sending a chat message carry an `Idempotency-Key` (`useForm.idempotencyKey()`; the chat page keeps its own). The key is reused on retry and renewed after a success or any edit. Server side it is claimed and finished inside the same transaction as the write (`services/idempotency.py`), so a failed request frees its key.
- Every way a listing or need is removed (owner, admin, expiry) writes a `removals` row in the same transaction as the delete (`services/removals.py`). An admin removal requires a reason (3-200 characters), which the owner is shown.
- Client validation (`src/utils/validate.js`) mirrors server limits (lengths, whole-rupee amounts, image count/size). Change both together; the server is authoritative.
- Never show an API code (`SELL`, `SP_L1`, `UPDATE_USER`) to a person: map it in `src/utils/labels.js`. Screens say "listing", "need" and "enquiry" (interest).
- CSP ships report-only (`CSP_ENFORCE=false` in `vite.config.js`). Don't flip it without the burn-in described in the runbook.

---

## Gotchas that waste time

- Starting uvicorn/pytest/alembic from the repo root fails to find `.env`/`alembic.ini`. `cd backend` first.
- Tests use SQLite: they won't catch Postgres-specific behaviour (native enums, `ILIKE`, advisory locks, varchar overflow → 500).
- Rate limiters are in-memory, per process. Tests clear them in the autouse fixture; if you add a limiter, add it to that list in `conftest.py`.
- No admin can be created via the API at first – set `is_admin` in the DB.
- The SPA does not call every API route; run `python scripts/security/openapi_diff.py` to see offered vs consumed routes. A need is answered only through an offer (`routers/offers.py`). Don't assume UI parity with the API.
- `App.jsx`, `AuthContext.jsx`, `Cards.jsx`, `Ui.jsx`, `HomePage.jsx` are dense one-liners. Edit minimally; don't reformat unprompted (that's a separate, reviewable change).
- Removing images from Cloudinary is best-effort: a failure is logged and never fails the delete, so a few orphans are possible. Keep that pattern.

---

## Change workflow (standing instruction from the owner, 2026-12-10)

Every fix or feature, however small, goes through an issue and a pull request:

1. **Issue first.** Open a GitHub issue: what is wrong or wanted, where, and how it will be checked.
2. **Branch** from `deploy/neon-cloudrun-cloudflare-pages` and commit there (failing test first, as above).
3. **Pull request, early.** As soon as the branch has its first commit, push it and open a **draft** pull request into `deploy/neon-cloudrun-cloudflare-pages` whose description says `Closes #<issue>` (GitHub needs at least one commit to open one). Keep committing to it; mark it ready when the work is done and verified.
4. **Review it yourself.** Read the whole diff: every hunk traces to the issue. Wait for every check, including ones the ruleset does not require (CodeQL, Dependency review), and fix or explain any red one.
5. **Merge it yourself** with a rebase merge (no merge commit), pinned to the reviewed head: `gh pr merge <n> --rebase --match-head-commit <full sha>`. Then prove the deploy branch's tree equals the PR head's tree, check the live site or API, and delete the branch. The issue closes with the merge.

Stop and ask the owner before merging when the PR:
- adds or changes an Alembic migration (test it on a Neon branch first: production runs migrations at startup);
- touches production data or infrastructure, deletes files, drops or renames columns, or bumps a dependency's major version.

## Ask first (outward-facing or hard to reverse)

- **Merging is deploying.** The deploy branch accepts changes only through a pull request with the required checks (a GitHub ruleset). A merge updates Cloud Run (Cloud Build trigger; traffic follows the latest revision) and the Pages site with no further approval. Never force-push, rebase shared branches, bypass the ruleset, or merge outside the workflow above.
- Anything touching production data or infrastructure: Neon, Secret Manager, Cloud Run settings, Cloudflare, GitHub environments/secrets, Cloudinary assets. Prefer giving the user the exact command to run.
- Deleting files, dropping/renaming columns, rewriting history, dependency major-version bumps.
- Don't run ZAP or load tests against production. Use synthetic data only.

---

## Conventions

- Python 3.12, sync SQLAlchemy 2 style (`select(...)`, `db.scalar/scalars`), Pydantic 2 schemas with explicit `response_model`s, `HTTPException` with plain-English `detail`. Strip incoming strings before saving. Use eager loading (`joinedload`/`selectinload`) to avoid N+1.
- Business rules live inline in routers; keep functions small and guard-clause style rather than adding layers.
- React: function components + hooks, local state per page, all HTTP through `src/services/api.js`, enums as uppercase strings matching the backend.
- Dependencies are pinned and audited in CI. Add one only if the standard library or existing stack can't do the job, and say why.
- Comments explain *why* (constraints, security reasoning), not what the code says.

## Keep the docs true

If you change behaviour, update the matching wiki page in the same change (API shape → `API-Reference.md`; env var → `Configuration-Reference.md`; schema → `Data-Model.md`; fixed a listed bug → remove it from `Known-Limitations-and-Gaps.md`). Security-relevant changes also touch `docs/security/`. Mark claims you couldn't verify as such rather than stating them as fact.

## Communication

Be direct and concise. Lead with the result or the question. When you change something, say what and why in a few lines, and call out anything you did *not* verify. Disagree plainly when you think an approach is wrong – then do what the user decides.
