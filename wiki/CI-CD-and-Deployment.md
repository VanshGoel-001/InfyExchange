# CI/CD & Deployment

> **Status:** deployed successfully – Cloudflare Pages (<https://infyexchange.pages.dev/>) → Cloud Run → Neon. See the [live snapshot](Operations-and-Troubleshooting.md#live-deployment-snapshot). **Pushing to the deploy branch updates production.**

All automation is in `.github/workflows/`:

| File | Trigger | Purpose |
| --- | --- | --- |
| `ci.yml` | push to `main`, `ship`, `deploy/neon-cloudrun-cloudflare-pages`; every pull request | Quality and security checks only. It does not deploy |
| `cloud-run-deploy.yml` | `workflow_call` (nothing calls it) | Legacy: build, scan and deploy the API from GitHub. Not used |
| `pages-deploy.yml` | `workflow_call` (nothing calls it) | Legacy: build the SPA and deploy it from GitHub. Not used |

Dependabot (`.github/dependabot.yml`) opens grouped weekly update PRs for GitHub Actions, npm (`/`), pip (`/backend`) and Docker (`/backend`).

## Pipeline shape

```mermaid
flowchart TD
    subgraph CI[ci.yml - every push/PR]
      F[frontend<br/>npm ci, audit, build]
      Bk[backend<br/>pytest, route check, bandit, pip-audit]
      S[secret-scan<br/>gitleaks, full history]
      D[dependency-review<br/>PRs only]
      Q[codeql<br/>JS/TS + Python]
      Cf[configuration-scan<br/>trivy misconfig + actionlint]
      Dc[deployment-config<br/>compose config + docker build]
    end
```

`ci.yml` does not deploy. **A push to the deploy branch is deployed by two services outside GitHub Actions, with no approval step and without waiting for CI:**

- **API:** a Cloud Build trigger on `deploy/neon-cloudrun-cloudflare-pages` builds the service from source (`backend/Dockerfile`) and creates a new Cloud Run revision. Only the image changes; the service's variables and settings are managed by hand on Cloud Run.
- **Site:** Cloudflare Pages builds from Git (as reported by the owner, not verified here).

Because CI no longer gates the deploy, a red check does not stop a release: look at CI before you push. `cloud-run-deploy.yml` and `pages-deploy.yml` are kept but no job calls them, so the two "Legacy" sections below describe unused workflows. `dependency-review` runs only on pull requests.

## CI jobs in detail

| Job | What it runs |
| --- | --- |
| `frontend` | Node 22, `npm ci`, `npm audit --audit-level=high`, `npm run build` |
| `backend` | Python 3.12 in `backend/`: upgrade pip/setuptools/wheel/certifi, `pip install -r requirements-dev.txt`, `python -m pytest -q`, `python ../scripts/security/openapi_diff.py --strict` (fails when `src/services/api.js` calls a method + path this commit's backend does not serve), `python -m bandit -r app -q`, `python -m pip_audit -r requirements.txt` |
| `secret-scan` | Downloads Gitleaks 8.30.1, verifies its SHA-256, scans all history with redaction; any finding fails |
| `dependency-review` | `actions/dependency-review-action`, fails on severity high+ |
| `codeql` | Matrix `javascript-typescript`, `python`; query suites `security-extended,security-and-quality`; needs `security-events: write` |
| `configuration-scan` | Trivy filesystem **misconfiguration** scan (HIGH/CRITICAL fail) and `actionlint` over the workflows |
| `deployment-config` | `docker compose config -q` in `backend/` and `docker build` of the API image |

All third-party actions are pinned to full commit SHAs (the version is kept in a trailing comment).

### Live API contract (`live-api-contract.yml`)

The `--strict` check only proves the code agrees with itself. Production can still disagree, because the site and the API are deployed by different services and either can fail on its own. On 2026-12-09 the API answered with exactly the routes of commit `d620bfb` (59 operations, probed one by one), while the deploy branch was at `b3f02af` and the live site called 32 operations that API did not have. The cause (confirmed 2026-12-10 with `gcloud run revisions list` and `gcloud builds list`): every build since 2026-12-07 succeeded and its revision became Ready, but **traffic was pinned to revision `infyexchange-api-00012-6z6`** (`d620bfb`) instead of following the latest revision, so each new revision got 0%. New revisions still ran their migrations at startup, so Neon moved ahead while the old code served it, which was safe only because migrations stay backward-compatible. Fix and prevention: `gcloud run services update-traffic infyexchange-api --region asia-southeast1 --to-latest` (traffic then follows every new revision), and the **Live API contract** workflow below to catch it if it happens again.

`live-api-contract.yml` runs `openapi_diff.py --live` against `vars.API_ORIGIN` (or the Cloud Run URL written in the workflow) every 6 hours, on demand, and 10 minutes after a push to the deploy branch (Cloud Build deploys on its own and can lag). It fails when the deployed API does not serve a call the checked-out `api.js` makes. Its probes carry no token and empty bodies; see [Testing](Testing.md#api-contract-diff).

## Legacy: API deployment workflow (`cloud-run-deploy.yml`, not used)

Kept for reference; nothing calls it today. It runs in the `neon-staging` GitHub environment with `id-token: write`; a concurrency group (`cloud-run-neon-staging`, no cancellation) serialises deploys.

1. **Authenticate** to Google Cloud with Workload Identity Federation (`google-github-actions/auth`), then `setup-gcloud` and `gcloud auth configure-docker <region>-docker.pkg.dev`.
2. **Build and push** with `docker buildx build --platform linux/amd64 --provenance=mode=max --sbom=true`, tagged `<region>-docker.pkg.dev/<project>/<repo>/infyexchange-api:<git sha>`. The digest is read from BuildKit's metadata file and validated as `sha256:<64 hex>`; all later steps use `…/infyexchange-api@<digest>`.
3. **Pull** the exact digest, generate a **CycloneDX SBOM** with Trivy and upload it as an artifact retained 90 days.
4. **Block** on fixable HIGH/CRITICAL vulnerabilities (OS and library) in that image.
5. **Deploy** the same digest:

   ```text
   gcloud run deploy $CLOUD_RUN_SERVICE --image $IMAGE --project $GCP_PROJECT_ID --region $GCP_REGION
   ```

   The deploy changes **only the container image**. Every other setting of the service (environment variables, secrets, memory, CPU, concurrency, scaling, service account, public access) is managed by hand on Cloud Run and is left exactly as it is, so a push can never reset or remove something you set there. To change one, edit the service in the Cloud Run console.

6. **Health check:** read the service URL and `curl --fail --retry 5 --retry-delay 5 <url>/health`.

The container applies pending migrations at startup under an advisory lock (see [Data Model](Data-Model.md#migrations)); with `ENVIRONMENT=production` a failed migration stops the instance from starting, so Cloud Run will not route traffic to a bad revision.

## Legacy: SPA deployment workflow (`pages-deploy.yml`, not used)

1. Checkout the exact commit, Node 22, `npm ci`.
2. Build with `VITE_API_BASE_URL` and `VITE_GOOGLE_CLIENT_ID` (repository variables, baked into the bundle). The build itself rejects a `VITE_API_BASE_URL` that does not end in `/api`.
3. `wrangler pages deploy dist --project-name=<project> --branch=deploy/neon-cloudrun-cloudflare-pages`.

> The `--branch` value controls which Pages deployment environment is used. If the Pages project's *production branch* is not set to this branch, Cloudflare treats the upload as a **preview** deployment (inference from how Pages works – verify in your Pages project settings).

`dist/_headers` (generated) and `dist/_redirects` (copied from `public/`) ship with the bundle.

## One-time setup

Production as deployed today needs: a Cloud Build trigger on the deploy branch, a Cloudflare Pages project connected to the repository (with `VITE_API_BASE_URL` and `VITE_GOOGLE_CLIENT_ID` set as build variables there), and the API's environment variables set by hand on the Cloud Run service ([Configuration Reference](Configuration-Reference.md)). Two ordering points are easy to miss:

- `VITE_API_BASE_URL` needs the Cloud Run service URL, so deploy the API first and then the site.
- The Pages project's production branch should be the deploy branch, otherwise a push is only a preview deployment.

The GitHub variables and secrets listed in the [Configuration Reference](Configuration-Reference.md#github-actions-variables-and-secrets) and the Workload Identity setup in the [Security Runbook](../docs/security/SECURITY_RUNBOOK.md) are needed only to bring the legacy workflows back.

## Releasing

1. Open a pull request into the deploy branch (a GitHub ruleset refuses direct pushes and requires the CI checks), with an issue it closes; see the change workflow in `CLAUDE.md`. Merge it with a rebase merge. On the merge, Cloud Build and Cloudflare Pages deploy on their own, with no further approval step.
2. Check the new Cloud Run revision is Ready and `/health` returns 200, then run the **Live API contract** workflow (or `python scripts/security/openapi_diff.py --live <api-origin>`): `/health` stays 200 on an old revision, so it cannot tell you the new one is serving.
3. Check the Pages deployment finished.
4. Smoke test from the Pages origin: register/login, create a listing with an image, send and accept an interest, reveal contact, and (with an admin) open `/admin`. Confirm `/docs` returns 404 on the API and that CORS rejects another origin. Use synthetic accounts and data.

## Rollback

- **API:** Cloud Run keeps previous revisions. Shift traffic back with `gcloud run services update-traffic "$CLOUD_RUN_SERVICE" --to-revisions=<good-revision>=100 --project … --region …`, then revert the source and push so Git matches production.
- **Database:** migrations are not automatically reversed. Before rolling back, confirm the previous revision works with the current schema – this is why changes must be backward-compatible across one release. For data recovery use Neon point-in-time restore/branching and record the measured recovery time.
- **SPA:** redeploy a previous commit or use Cloudflare Pages' rollback to an earlier deployment.

## Branch notes

- `main` and `ship` run CI only. The pipeline doc states `main` uses a separate Oracle/Cloudflare strategy that is not in this repository; production deploys only from `deploy/neon-cloudrun-cloudflare-pages`.
- The repository's git history shows the progression from a Caddy-based deployment to Cloud Run + Pages (`Add Caddy deployment and CI setup` → `Deploy Neon backend on Cloud Run and Pages` → `Run branch deployments from CI` → hardening commits).
