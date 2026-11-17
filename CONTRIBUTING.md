# Contributing to InfyExchange

InfyExchange is a live community project and **not open source: all rights are reserved**, and there is no
licence for reuse. Contributions are **by invitation**. If you were invited (or you want to propose something),
open an issue first and say what you have in mind.

It is live and used by real people, so changes are kept small, tested and easy to review.

## Before you start

- Read `CLAUDE.md` (the rules of the codebase) and `wiki/Home.md` (how it works).
- For anything bigger than a small fix, open an issue first and say what you plan to do.
- **Security problems are reported privately.** See `SECURITY.md`. Do not open a public issue for them.

## Running it locally

Backend, from `backend/`:

```
pip install -r requirements-dev.txt
docker compose up -d
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
python -m pytest -q
```

Frontend, from the repository root:

```
npm ci
npm run dev
npm run build
```

Use your own local database and your own Cloudinary account. Never point a local run at production.

## What a good change looks like

- It does one thing. Unrelated clean-ups go in their own pull request.
- Backend changes come with tests, and `python -m pytest -q` passes.
- Frontend changes pass `npm run build`, and you have looked at them in a browser at desktop and phone width.
- A database change is an Alembic migration that still works with the previous release (no dropped or
  renamed columns in the same release).
- If behaviour changes, the matching page in `wiki/` changes in the same pull request.
- No secrets, tokens or real personal data in code, tests, screenshots or logs.

## Rules that are not negotiable

- Contact details (email, phone) leave the API only through the contact endpoint, and only for the two
  people in an accepted enquiry.
- Every non-public endpoint requires a logged-in user; admin endpoints require an admin.
- User-written text is rendered as plain text. No `dangerouslySetInnerHTML`.

## Pull requests

Describe what changed and why, how you tested it, and anything you could not test. Screenshots help for
anything visual.
