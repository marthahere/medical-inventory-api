# Medical Inventory API

An API for tracking supplies in a hospital or research lab. It keeps track of what comes in, what gets used and how much is left. You can also upload a CSV of stock changes and have it processed in the background. All data is fictional.

Built with FastAPI, PostgreSQL and SQLAlchemy and deployed on Render. The live site opens the interactive API docs where you can register and try the endpoints. On the free plan the service sleeps when idle and the first request can take about a minute. The free database also expires after 30 days.

See [docs/data-model.md](docs/data-model.md) for the tables and queries.

## Running locally

You'll need Python 3 and PostgreSQL. Clone the repo, then from its folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

psql -U postgres -c "CREATE DATABASE inventory;"
psql -U postgres -c "CREATE DATABASE inventory_test;"
cp .env.example .env
```

Set `JWT_SECRET` in `.env` to a random value (`openssl rand -hex 32` works) and update the database URLs if your password isn't `postgres`. Then:

```bash
uvicorn app.main:app --reload
pytest
```

The API runs at http://127.0.0.1:8000 and creates its tables on startup.

## Endpoints

Everything except registration, login and health needs an `Authorization: Bearer <token>` header and returns `401` without one.

| Endpoint | What it does | Status codes |
| --- | --- | --- |
| `POST /auth/register` | Create an account | 201, 409, 422 |
| `POST /auth/login` | Log in and get a token | 200, 401 |
| `POST /supplies` | Create a supply | 201, 409, 422 |
| `GET /supplies` | View your supplies and current stock | 200 |
| `GET /supplies/{id}` | View one supply | 200, 404 |
| `POST /supplies/{id}/movements` | Add or use stock | 201, 200 for a retry, 404, 409, 422 |
| `POST /imports` | Upload a CSV | 202, 413, 422 |
| `GET /imports/{id}` | Check import status | 200, 404 |
| `GET /health` | Check if the API is running | 200 |

Movements need an `Idempotency-Key` header. Sending the same movement twice with the same key only counts once and the second call returns `200`. The same key with a different request returns `409`.

Errors include an error code, message and field, like `409 insufficient_stock` when you try to use more than you have. Someone else's supplies and imports return `404` and not `403` so their IDs can't be discovered.

## CSV imports

Files need the columns `supply,delta,reason` and every supply listed must already exist. There's an example at `sample/stock.csv`. A job's status is `queued`, `running`, `done` or `failed`.

Each job runs in one transaction so a bad row fails the whole import and no stock changes.

If the worker dies partway through, nothing is half applied because the stock changes and the `done` status are saved together. A worker takes a job with a 60 second lease and when it runs out, the next check picks the job up and runs it again. Each row has its own key so a second run ends up in the same place. After 3 attempts, the job is marked `failed` with an error at `GET /imports/{id}`.

The worker runs inside the web service and checks every 2 seconds. On Render's free plan queued jobs wait until the service wakes up.

## What I'd change at 10x the traffic

- Store stock balances instead of recalculating them from every movement.
- Move the worker into a separate service with a proper job queue.
- Add rate limits to registration and CSV uploads.
- Add database migrations instead of creating tables on startup.