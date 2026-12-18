# AQI Alerts: a FastAPI full-stack project with scheduled email alerts

A fork of the open-source [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template) (MIT license), extended with an **air-quality alert system**. Users subscribe to a city and an AQI threshold, and a background job emails them when the forecast reaches that threshold.

> The authentication, user management, items, frontend and Docker setup come from the original template. The alert feature described below is my addition. The original template documentation is kept in [`TEMPLATE_README.md`](TEMPLATE_README.md).

## What I added

- **Alert subscriptions:** a new database table and migration, linked to users.
- **REST API** (`/api/v1/alert-subscriptions/`) to create, list and delete a user's alerts. Each user only sees and deletes their own.
- **Input validation:** the AQI threshold must be 0 to 500, city names are trimmed and normalized, blank cities are rejected, and a user cannot subscribe to the same city twice (case-insensitive).
- **Forecast module** that reads recent AQI readings per city from a dataset and returns a forecast.
- **Alert engine:** compares each subscription's threshold with the forecast and sends an HTML email using a Jinja template. A 24-hour cooldown prevents repeat emails, inactive users are skipped, and a failed send is not marked as notified, so it is retried on the next run.
- **Background scheduler** that runs the check at startup and then every 24 hours.
- **Admin endpoint** (`POST /api/v1/alert-subscriptions/run-check`, superusers only) to trigger a check manually.
- **39 new tests** (17 for the API, 22 for the alert and forecast logic).

## How it works

```
User ──► POST /alert-subscriptions/ ──► PostgreSQL (alertsubscription table)
                                              │
Scheduler (every 24 h) / admin run-check ─────┤
                                              ▼
                              forecast_aqi(city) ──► compare with threshold
                                              │
                                              ▼
                       send_email() via SMTP ──► user inbox
                                              │
                                  last_notified_at updated
```

## Tech stack

Python, FastAPI, SQLModel, PostgreSQL, Alembic, Pydantic, pytest, Docker Compose, GitHub Actions, Mailpit (local email testing). The frontend is the template's React app.

## Run it locally

Requires Docker Desktop.

```bash
git clone https://github.com/SANYARAITANI28/full-stack-fastapi-template.git
cd full-stack-fastapi-template
```

1. Open `.env` and replace every `changethis` value (`SECRET_KEY`, `FIRST_SUPERUSER_PASSWORD`, `POSTGRES_PASSWORD`) with random strings:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
2. Start the stack:
   ```bash
   docker compose watch
   ```
3. In a second terminal, create the database tables and the first admin user:
   ```bash
   docker compose exec backend bash scripts/prestart.sh
   ```
4. Open:
   - App: http://localhost:8000
   - API docs: http://localhost:8000/docs
   - Email inbox (Mailpit): http://localhost:8025

Log in with `FIRST_SUPERUSER` and `FIRST_SUPERUSER_PASSWORD` from `.env`.

### Try the alerts

1. In the API docs, click **Authorize** and log in.
2. `POST /api/v1/alert-subscriptions/` with `{"city": "Delhi", "aqi_threshold": 200}`.
3. `POST /api/v1/alert-subscriptions/run-check` (superuser only).
4. Open http://localhost:8025 to read the alert email.

## Tests

```bash
docker compose exec backend bash scripts/tests-start.sh
```

97 tests pass (the template's plus the 39 new ones), and they run in GitHub Actions on every push.

The test suite's cleanup deletes every user in the development database, including the admin. Re-create it afterwards:

```bash
docker compose exec backend python app/initial_data.py
```

Set `ENABLE_SCHEDULER=false` to stop the scheduler from starting (the tests do this automatically).

## Current limitations

- The forecast is a **baseline**: the average of the last three AQI readings for a city in a static CSV file. Replacing it with a trained model is the next step.
- The scheduler runs inside the API process. That is fine for a single instance. With several workers, a dedicated worker or a task queue would be needed.
- Users manage alerts through the API; there is no frontend page for them yet.

## Credits

Based on the [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template) by Sebastián Ramírez and contributors, used under the MIT license. The AQI alert feature, its tests and this documentation were written by [Sanya Raitani](https://github.com/SANYARAITANI28).
