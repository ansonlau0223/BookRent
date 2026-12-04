# BookRent

BookRent is a book rental and reservation system. It provides sign-in and role-based access, inventory for individual physical copies, concurrency-aware rentals and reservations, an AI catalog and site assistant, email notifications through a transactional outbox with retry backoff, and an admin dashboard.

## Architecture

- **FastAPI** receives requests, serves the static HTML pages, and enforces authentication and admin authorization.
- **Services** implement catalog, rental, reservation, account, and email workflows.
- **SQLAlchemy and PostgreSQL** store the catalog, copies, users, rentals, reservations, and email outbox.
- **Frontend pages** in `frontend/` are served by the application.
- An in-process **email worker** polls the outbox every 10 seconds. OpenRouter provides optional AI assistance; Brevo provides optional email delivery.

Run one application process/replica with this setup: each app process starts its own email worker, and the current outbox worker does not coordinate claims across replicas.

## Requirements

- Python 3.14 (the version used for local testing and the application image).
- Docker Desktop or Docker Engine with the Compose plugin.
- PostgreSQL 16, provided by Docker Compose. Local commands below use port 5432.

Direct dependencies are pinned in `requirements.txt`; transitive packages are resolved by pip. Docker images may need network access to download dependencies on the first build.

## Configuration and secrets

Copy `.env.example` to `.env` and replace its placeholders with your own values. In PowerShell:

```powershell
Copy-Item .env.example .env
```

Set a strong unique `JWT_SECRET`, `ADMIN_PASSWORD`, and `POSTGRES_PASSWORD`, and choose `ADMIN_EMAIL`. Keep PostgreSQL credentials consistent between `POSTGRES_*` and the host-side `DATABASE_URL`. Use URL-safe characters for the database user and password because Compose inserts them into the container's connection URL. If you use a custom host port, update `DATABASE_URL` accordingly. An existing PostgreSQL volume keeps the credentials with which it was initialized; changing `.env` alone does not change that database password.

`.env` is ignored by Git and excluded from the Docker build context. `.env.example` contains placeholders only. Leave the OpenRouter and Brevo values blank if those providers are not configured. The assistant falls back to its rule-based provider; email jobs cannot be delivered without Brevo and will eventually appear in the failed-email dashboard. Never commit real credentials.

Set `APP_BASE_URL` to the browser-accessible application origin (development default `http://127.0.0.1:8000`). Registration verification requires a working Brevo configuration and an inbox reachable by the user.

## Local development

From the repository root, create and activate a virtual environment, then install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

For Windows Command Prompt use `.venv\Scripts\activate.bat`; on macOS/Linux use `source .venv/bin/activate`.

After creating `.env`, start the database and apply all migrations **before starting the app**:

```powershell
docker compose up -d db
python -m alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --reload
```

After upgrading, run `python -m scripts.check_reservation_schema` for a read-only check that the migration head and reservation/profile queries match the configured database.

The seed command inserts sample books only if the catalog is empty. It creates the configured admin account if absent; if the email already exists, it sets that account's role to admin and does not replace its password. Use the seed command only for a development database you intend to populate. Open `http://127.0.0.1:8000/` and the interactive API docs at `/docs`.

## Docker Compose

After configuring `.env`, build and start the database, apply migrations, optionally seed development data, and start the application:

```powershell
docker compose build
docker compose up -d db
docker compose run --rm app python -m alembic upgrade head
docker compose run --rm app python -m app.db.seed
docker compose up -d app
```

Compose waits for PostgreSQL's healthcheck before running the app or one-off commands. The app connects to host `db` inside Compose and is published at `http://localhost:8000/`; PostgreSQL data stays in the existing `bookrent_data` volume. The seed command is optional and is intended for development. Migrations are explicit, not automatically run at startup. `docker compose down` stops the stack without deleting its volume.

## Render and Neon demo deployment

This setup is intended for a single-instance course demo, not a horizontally scaled production service. Push the desired commit to GitHub before connecting Render; no secrets belong in Git.

1. Create a Neon project and database. Copy its PostgreSQL connection string, including its SSL parameters, into a secure environment variable named `DATABASE_URL`. A Neon `postgresql://` URL is normalized to SQLAlchemy's installed `psycopg` driver. Keep `sslmode=require` (and any supplied channel-binding option). Use Neon's **direct**, non-pooler connection for migrations. The app checks pooled connections before reuse after idle disconnects.
2. From a trusted local shell with this repository's dependencies installed, set `DATABASE_URL` to the Neon URL and set `JWT_SECRET`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD` in that shell. Verify the target is the new Neon database, not the development database. Run `python -m alembic upgrade head`, then `python -m alembic current` and confirm head `a8c713e5d942`. Migration is a separate, deliberate step: never drop or reset a database. Render Free has no shell or pre-deploy command; repeat the migration once before deploying later schema changes, while coordinating with the running service.
3. If initial demo data is wanted, run `python -m app.db.seed` **once against that Neon database** in the same trusted shell. It adds the sample catalog only when the catalog is empty and creates the configured admin if absent. If that email already exists, it promotes that user to admin without changing its password; choose the email carefully. Seeding is not run on app startup. Clear the shell's temporary environment afterward.
4. Create a Render Free Web Service from the GitHub repository, using the included `render.yaml` Blueprint (Docker runtime), or manually choose Docker and set health-check path `/health/ready`. Configure the environment variables below in Render's dashboard before starting the service. Set `APP_BASE_URL` to `https://<your-service>.onrender.com` using the actual public URL and redeploy after setting it; otherwise verification links will not reach the deployed site. Frontend and API share the same origin, so no permissive CORS configuration is required.
5. Deploy, open `/health/ready` and `/health/live`, then open the public home page and test registration, verification and login. Avoid entering real secrets in commands, Git, issue reports, screenshots or logs.

| Render variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Neon PostgreSQL URL with TLS parameters; keep secret. |
| `APP_BASE_URL` | Public HTTPS origin for verification links. |
| `JWT_SECRET` | Long random secret for JWT signing and verification email token derivation; keep stable and secret. |
| `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES` | Optional; defaults `HS256` and `60`. |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Seed account email and password; password is required by settings even when not seeding. |
| `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `BREVO_SENDER_NAME` | Brevo HTTPS email delivery and verified sender; name defaults to `BookRent`. Registration emails require a working configuration. |
| `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` | Optional AI provider and model; without the key the deterministic fallback is used. |

The Docker command is `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --no-access-log` (executed by a shell to expand `PORT`). It disables Uvicorn access logs so verification tokens in manually supplied query URLs are not logged; application request logs include the path, not the query. Brevo uses its HTTPS API, not SMTP. Do not scale to multiple processes or instances: each starts an independent in-process outbox worker and delivery claims are not coordinated.

[Render Free](https://render.com/docs/free) spins down after inactivity and may take time to wake; its worker pauses while asleep, delaying verification and other emails. Local files are ephemeral. [Neon scale to zero](https://neon.com/faster) can suspend an idle compute endpoint, although the worker's polling may keep it active while the app runs. Free-tier quotas and provider terms can change; check the provider dashboards. Render's [pre-deploy command](https://render.com/docs/deploys) is available on paid services, not the Free plan.

## Testing and contract

```powershell
python -m pytest
```

The suite includes a drift check comparing the generated OpenAPI schema against `contract/openapi.json`. When intentionally changing the API contract, regenerate that file and rerun the suite.

## Health and operations

- `GET /health/live` reports whether the application process is running and does not query external dependencies.
- `GET /health/ready` checks database connectivity; it returns 200 when ready or 503 when the database cannot be reached. It does not depend on OpenRouter or Brevo.

Requests receive an `X-Correlation-ID` (or reuse one supplied by the caller). Request start and finish events and unhandled exceptions are logged with the ID. The global exception handler attempts an admin email alert for unexpected errors when Brevo is configured; a provider failure does not replace the error response. Failed email jobs are visible in the admin dashboard.

## Catalog and account workflows

New accounts must verify their email before login. Registration saves the unverified user and a verification email in the same transaction; the worker delivers the message. The link expires after 24 hours. `POST /auth/verify-email` consumes the token and `POST /auth/resend-verification` issues a replacement with a generic response; resends for an account are limited to once per minute. A replacement invalidates the old token. The account stores a SHA-256 hash; the outbox stores a random nonce and the worker derives the token using a domain-separated HMAC with the JWT secret just before sending. Changing that secret invalidates unsent verification links. The link uses a URL fragment to avoid sending the token in server access logs; it is cleared from browser history by the verification page. Consumed links cannot be reused. Apply `python -m alembic upgrade head` before running the updated app: the migration marks existing users verified, and newly registered users start unverified.

After verification, users sign in with a JWT stored in browser local storage. Protected API routes validate the token; admin routes also check the user's role. Profile shows the user ID, rentals and reservations. The catalog supports text, genre, tags, availability, minimum year and rating filters, sorting, and pagination. Tag matching defaults to ALL; users can choose ANY. Signed-in users can submit book reviews.

Each title may have several physical copies. Creating a rental assigns a copy and marks the rental **active** and **awaiting pickup**. An admin confirms pickup, changing pickup status to **picked up**, then can confirm a return, changing rental status to **returned**. An admin may cancel an active rental instead. Return is rejected before pickup; cancellation remains available. Start and due dates are set when the rental is created, not when pickup is confirmed. A pickup location is optional.

When no copy is available, a reservation waits at the title level. A return or admin cancellation promotes the first waiting reservation and links the exact physical copy to it as **ready**. The user can select Rent now; the same copy is rented, the reservation becomes **fulfilled**, and the rental awaits pickup. Cancelling a ready reservation transfers or releases its copy. Reservation history includes cancelled and admin-cancelled states. Historical reservation creation times are unknown and stored as null.

## Administration and email

The admin dashboard provides rental pickup, return and cancellation; reservation cancellation; user and inventory views; catalog and copy management; and tag management. Available or retired copies can be deleted with an unused book. A book with rental, reservation or review history, or a rented or reserved copy, cannot be deleted. Deleting a tag removes its book associations, not the books.

Relevant business changes and email jobs are committed together through a transactional outbox. An in-process worker polls every 10 seconds and delivers through Brevo. After failures it schedules retries after 30 and 60 seconds; the third failure becomes **failed**. Admin Retry resets and immediately attempts a failed job. Mark as Manually Sent changes it to **sent_manually** and removes it from the failed queue.

Failed-email transitions and manual retries are handled in the email service. Each outbox job uses a stable Brevo idempotency key on retries to reduce duplicate delivery after an ambiguous failure. Brevo documents a limited deduplication window: its [transactional-email changelog](https://developers.brevo.com/changelog/2021/11/10) says 15 minutes, while its newer [batch guide](https://developers.brevo.com/docs/heterogenous-versions-batch-emails) says 30 minutes. Later retries may send again. A duplicate response is not automatically treated as delivery confirmation, and provider behavior should be verified before relying on it as a delivery guarantee.

## API evolution

Each of these changes is additive for clients that tolerate additional response fields:

- `pickupLocation` is optional in rental requests, so older requests can omit it.
- `pickupStatus` is an additional rental response field; `/admin/rentals/{rental_id}/pickup` is a new admin route.
- Admin book, tag and copy management operations, including safe deletion, are additional routes.
- `createdAt` is an additional field in user and admin reservation responses; legacy records may contain null.
- The catalog `tagMode` query parameter supports `all` and `any`; omitting it preserves the previous ALL behavior.
- Verification columns are internal; `POST /auth/verify-email` and `POST /auth/resend-verification` are additive routes.
- Login for newly registered, unverified accounts intentionally returns 403 until verification. Existing accounts are marked verified by the migration.

Existing paths and request-required fields remain available, so no new major API version was introduced. The pickup policy also changes behavior: a return now conflicts until pickup is confirmed. Clients that previously returned a newly created rental directly must adjust; unchanged paths alone do not guarantee behavioral compatibility. Some dynamic response bodies, including `/me/reservations`, are not described field-by-field in the current generated OpenAPI schema.

## Concurrency and Stability Validation

Rental and reservation lifecycle operations take a PostgreSQL `FOR UPDATE` lock on the book first, followed by the affected rental, reservation, and physical-copy rows as needed. This serializes competing changes for one title; it prevents two requests from renting the same available copy and makes reservation promotion follow ascending reservation ID. A returned copy can be linked to only the first waiting reservation, and a ready reservation owns its particular copy. The database's unique `(user_id, idempotency_key)` constraint protects requests across different titles as well; retries of an identical request return the same rental, while a changed request with that key conflicts.

The PostgreSQL integration tests use real independent HTTP requests, transactions, and row locks. They create and remove a random isolated schema per test and require a **disposable database named `bookrent_test`**. Never point them at a development or production database. The tests are skipped by ordinary `python -m pytest` unless `BOOKRENT_TEST_DATABASE_URL` is set. With Docker and PowerShell, an example using a disposable container is:

```powershell
docker run -d --name bookrent-test-pg -e POSTGRES_DB=bookrent_test -e POSTGRES_USER=bookrent_test -e POSTGRES_PASSWORD=local_test_only -p 127.0.0.1:55432:5432 postgres:16
# Wait until this reports accepting connections:
docker exec bookrent-test-pg pg_isready -U bookrent_test -d bookrent_test
$env:BOOKRENT_TEST_DATABASE_URL = 'postgresql+psycopg://bookrent_test:local_test_only@127.0.0.1:55432/bookrent_test'
python -m pytest test/integration/test_postgres_concurrency.py
Remove-Item Env:BOOKRENT_TEST_DATABASE_URL
docker rm -f -v bookrent-test-pg
```

Choose a free local port if 55432 is occupied. Use the project `.env` for the other application settings as described above; the test URL controls the separate integration database. Concurrent reservation queue positions reflect the serialized order in which requests acquire the book lock, not the order in which clients start sending requests.

For a live demo, use a controlled local database, two existing email-verified users, and a book with exactly one available copy. The script creates one real rental, so do not use production data. Supply `BOOKRENT_USER_A_EMAIL`, `BOOKRENT_USER_A_PASSWORD`, `BOOKRENT_USER_B_EMAIL`, and `BOOKRENT_USER_B_PASSWORD` as environment variables (avoid passwords in shell history), then run:

```powershell
python scripts/concurrency_test.py --base-url http://127.0.0.1:8000 --book-id 123
```

The script checks availability and both logins before competing requests. A valid run yields one `201` and one `409`; competing users must not have ready reservations for the book. The pre-check is a snapshot, so no other process should change its copies during the demo.

To measure a running local app, execute `python scripts/stability_smoke.py --url http://127.0.0.1:8000 --requests 100`. It reports success/error counts and average and p95 response times for sequential `GET /books` calls. This is a local stability/smoke measurement, not a production benchmark; results depend on the machine, data, and logging.

## Frontend pages and assistant

The static frontend uses shared CSS and JavaScript under `frontend/css/` and `frontend/js/`. Home provides catalog search and rental actions; separate Login and Register pages handle accounts; book detail pages show reviews and rental options; Profile and Admin have their own protected views. The navigation bar checks `/auth/profile` before showing the Admin link, and the backend remains responsible for authorization.

The user-facing assistant is shared by Home, Book, Profile, Login, and Register; it is not loaded on any Admin page. OpenRouter is the primary provider, with a deterministic rule-based fallback. Catalog context comes from the database. Its structured response carries intent, message, page, target, filters and book results. It saves the recent conversation, results, panel state, and any pending highlight in the current tab's `sessionStorage`, so internal navigation keeps the conversation and can highlight a destination control. For reliability, a browser refresh also retains the conversation; closing the tab clears its session storage. The assistant only navigates and highlights—it does not perform rental, reservation, or admin actions on the user's behalf.
