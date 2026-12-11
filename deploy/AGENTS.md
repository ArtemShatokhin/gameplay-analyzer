# deploy

Docker Compose stack, Dockerfiles and the environment template. Everything runs with one command from the repo root.
`worker/` is the hosted frontend on Cloudflare (see "Hosting for reviewers"), not the Compose `worker` service.

## Commands
```bash
cp deploy/.env.example deploy/.env       # then fill in the keys; never commit .env
docker compose -f deploy/docker-compose.yml up --build
docker compose -f deploy/docker-compose.yml up -d postgres s3          # only what integration tests need
docker compose -f deploy/docker-compose.yml logs -f worker
docker compose -f deploy/docker-compose.yml down                       # add -v only to wipe data (ask first)
```
Docker Desktop must be running first.

## Services
| Service | Does | Port (service default) |
|---|---|---|
| `postgres` | app tables, job queue, LangGraph checkpoints | 15432 on the host (a local Postgres often holds 5432) |
| `s3` | RustFS: S3 storage for videos, artifacts, frame cache (MinIO no longer publishes images) | 9000 API, 9001 console |
| `migrate` | `alembic upgrade head`, then `python -m gameplay_worker setup` (checkpoint tables and the bucket), then exits | none |
| `api` | `gameplay-api` under uvicorn | 8000 |
| `worker` | `gameplay-worker`; scale with `--scale worker=N` | none |
| `frontend` | the built UI under nginx, which also forwards `/api` to the API | 8080 |

`api` and `worker` start only after `migrate` has finished successfully. Postgres and S3 have health checks.
Ports bind to 127.0.0.1 only and can be changed in `deploy/.env`.

## Rules
- **Pinned images:** pin every image tag and note why a version was picked.
- **One Python image recipe:** `python.Dockerfile` takes `PACKAGE` and installs only that package (`uv sync --frozen
  --no-dev --package gameplay-<pkg>`) on Python 3.12. The worker image is also the `migrate` image.
- **Live by default:** a run uses the real plugin in every slot (`LIVE_PLUGINS` in `core`'s settings), so it needs
  both model keys in `.env`. `GA_DEFAULT_PLUGINS` overrides slots (JSON). `deploy/e2e.py` names the stubs.
- **`.env.example`:** lists every variable with a comment and no real values (`ANTHROPIC_API_KEY=`,
  `GEMINI_API_KEY=`, database URL, S3 endpoint and bucket, default plugin per slot). `.env` is git-ignored.
- **The worker image** must decode AV1 (the Clash of Clans recordings). It does, through PyAV.
  OpenCV's Linux wheel (4.12.0.88) cannot ("Missing Sequence Header"), so never decode video with OpenCV.
- **Recordings stay out of images.** They are uploaded through the API or the UI.

## Hosting for reviewers (deployed)
Reviewers get a shared link. The Docker Compose stack above stays the way to run everything locally.

- **Backend on Railway:** the `api`, `worker` and `migrate` services built from `python.Dockerfile`, Railway's
  Postgres, and a Railway Storage Bucket in place of RustFS. A bucket is S3-compatible (Tigris behind it, endpoint
  `https://t3.storageapi.dev`, region `auto`), private only, $0.015 per GB-month, 1 TB per workspace on Hobby.
  Railway's own volumes are capped at 5 GB on Hobby, so they hold Postgres only.
- **Frontend on Cloudflare** as a Worker that serves the static files and passes `/api/*` through to the Railway
  API (built: `deploy/worker`, Wrangler pinned in its package.json). Build the UI (`npm run build` in `frontend/`),
  then in `deploy/worker`: `npm install`, `npx wrangler deploy --var API_ORIGIN:https://<the API on Railway>`.
  Locally: `npx wrangler dev --var API_ORIGIN:http://127.0.0.1:8000` (no Cloudflare login needed). Vercel's free plan is for "personal or non-commercial use" only.
- **Sign-in with Cloudflare Access.** One-click Access on the Worker's workers.dev address; login by one-time PIN
  (a code sent to the email the person types; new Zero Trust accounts default to Cloudflare account login, so turn
  PIN on). One allow policy: emails ending in `@sensortower.com`, plus the project owner's own address. Free up to
  50 users; everyone who logs in takes a seat.
- **Spending is limited on the API keys:** the Anthropic key and the Gemini key (the first pass and the segments
  step use Gemini). The app has no spending cap of its own.
- **Demo recordings pre-uploaded:** the 12 recordings from the brief (6.3 GB) go into the bucket before review, so
  reviewers can start a run without uploading. Upload only: no analyses are run in advance.
- **Why uploads must skip the API:** the recordings are 350 MB to 1.4 GB. Railway closes a request whose body takes
  over 5 minutes (1.4 GB needs about 37 Mbit/s); Cloudflare's free plan caps a request body at 100 MB.

### What runs where
| Piece | Where | Set up |
|---|---|---|
| UI and the `/api` pass-through | Cloudflare Worker `gameplay-analyzer`: https://gameplay-analyzer.artemy-shatohin.workers.dev | `API_ORIGIN` = the Railway API address |
| `api` | Railway service `api`: https://api-production-7c14913d.up.railway.app | `uvicorn gameplay_api.main:app --host 0.0.0.0 --port 8000`, `PORT=8000` |
| `worker` | Railway service `worker` | `python -m gameplay_worker`; its pre-deploy command is Compose's `migrate` (`alembic ... upgrade head && python -m gameplay_worker setup`), so there is no third service; draining 30 s |
| Postgres | Railway's Postgres template | |
| Bucket | Railway bucket `recordings` (region ams) | |

- **Railway project** `gameplay-analyzer`, region EU West (`europe-west4-drams3a`) for every service. `api` and
  `worker` build from `deploy/python.Dockerfile` (the service's Dockerfile path), with `PACKAGE` as a service
  variable: Railway passes a service variable to the Dockerfile `ARG` of the same name.
- **Variables are references,** so nothing is copied: `GA_DATABASE_URL=postgresql+psycopg://${{Postgres.PGUSER}}:${{Postgres.PGPASSWORD}}@${{Postgres.PGHOST}}:${{Postgres.PGPORT}}/${{Postgres.PGDATABASE}}`,
  `GA_S3_ENDPOINT_URL=${{recordings.ENDPOINT}}`, `GA_S3_BUCKET=${{recordings.BUCKET}}`,
  `GA_S3_ACCESS_KEY=${{recordings.ACCESS_KEY_ID}}`, `GA_S3_SECRET_KEY=${{recordings.SECRET_ACCESS_KEY}}`,
  `AWS_DEFAULT_REGION=${{recordings.REGION}}`. `ANTHROPIC_API_KEY` on both services, `GEMINI_API_KEY` on the worker:
  piped from `deploy/.env` with `railway variable set NAME --stdin`, never printed (the keys are the ones in
  `deploy/.env`). The worker has `GA_S3_CORS_ORIGINS=["https://gameplay-analyzer.artemy-shatohin.workers.dev"]`.
  The API has `GA_ACCESS_TEAM_DOMAIN=https://arthomecloudflare.cloudflareaccess.com` and `GA_ACCESS_AUD` (the
  application's AUD tag; Zero Trust, Applications, "gameplay-analyzer - Cloudflare Workers", Additional settings).
- **Redeploy** from `gameplay-analyzer/`: `railway up --service worker --ci` (or `api`). `.railwayignore` keeps
  `.env` files, virtual environments and `node_modules` out of the upload. The UI: `npm run build` in `frontend/`,
  then in `deploy/worker`: `npx wrangler deploy --var API_ORIGIN:https://api-production-7c14913d.up.railway.app`.
- **Access:** the Worker's Access tab, "Protect this Worker behind Access", scope "All traffic", the reusable policy
  "Gameplay analyzer reviewers" (Allow: emails ending in `@sensortower.com`, or the project owner's address),
  session 24 hours. Login is the one-time PIN, the account's only identity provider. Access made the self-hosted
  application itself.
- **Recordings** were uploaded with `gameplay_api.upload_recordings --api https://api-production-7c14913d.up.railway.app`
  straight to the Railway API, before the API's token check was turned on, so no service token was needed. Adding
  recordings later through the script needs a service token (a Service Auth policy) or the UI.

**Found on the hosts:**
- Tigris rejects a CORS rule without `MaxAgeSeconds` ("Max-age must be greater than zero"); setup now sends the
  upload link's lifetime. It then answers the browser's pre-upload check with `Access-Control-Allow-Origin: *` for
  any origin, so the rule is accepted but not what decides; the signed link stays the credential.
- Access covers the Worker's static files too: `/`, `/assets/*` and `/api/*` all redirect to the login page.
- Through the Worker with stub plugins: `/health`, the three-step upload (5 MB in 6 s), a run with all 8 steps,
  a frame (JPEG) and playback (307 to a signed Tigris link, range request 206).
- Playback is served as `binary/octet-stream` (the three-step upload sets no content type); Chrome plays it anyway.
- Signed in through Access in a browser: the UI loads, a browser PUT to a signed upload link from the workers.dev
  address returns 200, a recording plays, and with the API's token check on, `/api/*` through the Worker works
  (the `Cf-Access-Jwt-Assertion` header reaches the API) while the Railway address alone answers 401.
- The 12 recordings (6.73 GB) went up as single signed PUTs over a connection of about 9 Mbit/s, the largest
  (1,388 MB) in 24 minutes: no 5-minute limit on the bucket's endpoint, and objects of 1.4 GB are accepted.
- The hosted database holds the 12 recordings under their 3 games and no runs; the bucket holds exactly those 12
  files. Test runs on the hosts must be removed afterwards (there is no job delete: delete the recording and
  register its file again), so reviewers never see a stub analysis.

Not verified: the chat's streamed answers through Access; a live (paid) run on the hosts; presigned URLs for each
part of a multipart upload.
