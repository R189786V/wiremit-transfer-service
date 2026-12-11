# Wiremit Transfers Service

First version of Wiremit's transfers service, built for the Graduate Trainee (Engineering) take-home practical.

Customers send money in USD to recipients they have saved. Wiremit charges **3% of the amount, with a minimum fee of USD 2.00**. The customer pays the amount plus the fee. Amounts must be between **USD 10 and USD 1,000** (inclusive).

No real money moves: the service validates a request, calculates the fee, and records the transfer.

## Where I focused and why

**Backend, with data integrity.** Money code has to be correct before it is fast or pretty, so I spent most of my time on:

- exact money arithmetic (`Decimal` in Python, `NUMERIC(12,2)` in PostgreSQL, never floats)
- strict input validation with clear 400 messages
- rules enforced in the database as well as the API (CHECK constraints and a composite foreign key), so a bug in the API cannot store a bad transfer
- 40 automated tests, including edge cases and failure paths
- a cancel that is a single atomic SQL statement, so it is safe if two requests arrive at once

I also set up Docker, Docker Compose and a GitHub Actions pipeline so the whole service starts with one command and is tested on every push.

## Tech stack

Python 3.12, FastAPI, psycopg 3 (plain SQL), PostgreSQL 16, pytest, Docker and Docker Compose, GitHub Actions.

## Start the service

You need Docker with Docker Compose.

```
git clone https://github.com/R189786V/wiremit-transfer-service.git
cd wiremit-transfer-service
docker compose up --build
```

This starts PostgreSQL, creates the tables from `database/schema.sql`, loads the sample data from `database/seed.sql`, waits until the database is healthy, then starts the API.

- Interactive API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health

Settings come from environment variables. The defaults are demo values that work without any setup. To change them, copy `.env.example` to `.env` and edit it (`.env` is git-ignored).

Reset the database to the sample data (this deletes all data):

```
docker compose down -v
docker compose up --build
```

Stop the service with `Ctrl+C`, or `docker compose down`.

## Run the tests

The tests run against a real PostgreSQL database. Each API test creates its own throwaway customer and recipient and deletes them afterwards, so the sample data is not touched.

```
docker compose up -d db
python -m venv .venv
```

Activate the environment (Windows PowerShell: `.\.venv\Scripts\Activate.ps1`, Linux/macOS: `source .venv/bin/activate`), then:

```
pip install -r requirements.txt
python -m pytest -v
```

By default the tests connect to `postgresql://wiremit_user:wiremit_password@localhost:5432/wiremit_db`. Set the `DATABASE_URL` environment variable to use a different database.

The same tests run on every push through GitHub Actions (`.github/workflows/ci.yml`), using a PostgreSQL service container. The workflow also builds the Docker image.

## API

| Endpoint | What it does | Status codes |
|---|---|---|
| `GET /health` | Returns `{"status": "ok"}` after checking the database | 200, 503 if the database cannot be reached |
| `POST /transfers` | Body: `customerId`, `recipientId`, `amount`. Validates, calculates fee and total, saves as PENDING | 201, 400 invalid input |
| `GET /transfers/{id}` | Returns one transfer | 200, 404 |
| `PATCH /transfers/{id}/cancel` | Cancels a PENDING transfer | 200, 404, 409 if not PENDING |
| `GET /customers/{id}/transfers` | Lists a customer's transfers, newest first. Optional `?status=` | 200, 400 bad status, 404 unknown customer |

Example (the sample data has customer 1 with recipient 1):

```
curl -X POST http://localhost:8000/transfers -H "Content-Type: application/json" -d '{"customerId": 1, "recipientId": 1, "amount": 100}'
```

```json
{
  "id": 12,
  "customerId": 1,
  "recipientId": 1,
  "amount": "100.00",
  "fee": "3.00",
  "total": "103.00",
  "status": "PENDING",
  "createdAt": "2026-12-11T08:30:00.123456+00:00"
}
```

Money is returned as strings so no precision is lost in JSON. An invalid request returns 400 with a message, for example `{"detail": "amount must be between 10 and 1000 USD"}`.

## Database

Files are in `database/`:

- `schema.sql`: the three tables (`customers`, `recipients`, `transfers`)
- `seed.sql`: 4 customers, 5 recipients and 11 transfers with a mix of statuses and dates
- `queries.sql`: the three required queries

Design decisions:

- `NUMERIC(12,2)` for money, never floating point.
- `CHECK` constraints: status can only be PENDING, PAID, FAILED or CANCELLED; amount between 10 and 1000; fee at least 2; `total = amount + fee`.
- A **composite foreign key** `transfers (recipient_id, customer_id)` references `recipients (id, customer_id)`. The database itself refuses a transfer whose recipient belongs to a different customer.
- Indexes on `(customer_id, created_at DESC)` for the customer history endpoint and `(status, created_at)` for finding old pending transfers.
- Timestamps are `TIMESTAMPTZ`. The sample data uses times relative to when it is loaded (for example "3 hours ago"), so the queries always return sensible results.

### The three queries

Run them against the running database. Linux/macOS:

```
docker compose exec -T db psql -U wiremit_user -d wiremit_db < database/queries.sql
```

Windows PowerShell:

```
Get-Content database\queries.sql | docker compose exec -T db psql -U wiremit_user -d wiremit_db
```

- **(a)** PENDING transfers older than 1 hour, joined to the customer and recipient names.
- **(b)** Total amount and total fees per customer for the current month, highest total first.
- **(c)** Customers who have never sent a transfer, using `NOT EXISTS`.

## Fee calculation (Task 2)

The colleague's function had four problems, all fixed in `app/fee.py`:

1. `0.3` is 30%, but the fee is 3%, so it must be `0.03`.
2. `fee == 2` compares and throws the result away. It must assign, so the USD 2.00 minimum never applied.
3. `round(fee)` rounds to a whole dollar and loses the cents. Fees need two decimal places.
4. Floats are unsafe for money. The fix uses `Decimal` with an explicit rounding rule (round half up).

`tests/test_fee.py` covers the five cases from the brief plus boundaries and rounding.

## Assumptions

- The limits of USD 10 and USD 1,000 are inclusive.
- `total = amount + fee`, so a 1,000.00 transfer has a fee of 30.00 and a total of 1,030.00.
- Fees are rounded half up to the cent. Amounts with more than 2 decimal places are rejected.
- A missing customer, a missing recipient, or a recipient that belongs to another customer is invalid input, so `POST /transfers` returns 400 for all three.
- Invalid IDs in the URL (zero, negative, too large) and invalid JSON also return 400.
- The `?status=` filter is case-insensitive. An unknown customer returns 404 on the history endpoint.
- Query (b) counts transfers of every status. "This month" uses the database server's clock (UTC).
- No login or authentication, as the brief does not ask for it.

## What I did not finish, and what I would do next

- Nothing from the brief is missing. I did not build the optional web page or mobile screen.
- Moving transfers to PAID or FAILED (payment processing) is out of scope. Only PENDING to CANCELLED exists.
- Authentication and per-customer access control.
- Pagination on the customer history endpoint.
- Database migrations with a tool such as Alembic instead of plain SQL files.
- An idempotency key on `POST /transfers`, so a retried request cannot create a duplicate transfer.
- A connection pool, structured logging and request IDs.
- Separate runtime and test dependency files, so the Docker image does not include pytest.
- A concurrency test for the cancel endpoint.
