# Parking Reservation

A learning project: a small Python app that models parking lots, spots and bookings. A booking service reserves and cancels spots and enforces the rules: no double-booking, open lots and in-service spots only, timezone-aware times, and prices in `Decimal`.

![checks](https://github.com/BANBAR1/Parking_Reservation/actions/workflows/checks.yml/badge.svg)

## Prerequisites

- Python 3.12
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- [Docker Desktop](https://docs.docker.com/get-started/get-docker/)

## Setup

```bash
uv sync
uv run pre-commit install
```

## Run

```bash
make db-up
make db-migrate
make db-seed
uv run python -m parking_reservation
```

`make db-up` starts the app's PostgreSQL database and waits until it is ready. `make db-migrate` applies pending schema migrations before the app uses the database. `make db-seed` loads the demo lots from `data/parking_lot.json` into the database. The app uses the database from `compose.yaml` by default.

Run `make db-migrate` again whenever a new migration is added.

To change the database schema, create a migration and apply it:

```bash
uv run alembic revision -m "describe the schema change"
make db-migrate
```

`DATABASE_URL` can point the app at a different PostgreSQL database:

```bash
DATABASE_URL=postgresql://user:password@host:5432/database uv run python -m parking_reservation
```

Stop the app's database when finished:

```bash
make db-down
```

`make db-down` stops the database without deleting its stored data.

## Test

```bash
make check
```

The tests need Docker running. They start and remove their own PostgreSQL container, so they do not use or change the app's database. The app's database may be stopped when running the tests.

## Project layout

```
src/
  parking_reservation/
    models/
    pricing.py
tests/
pyproject.toml
```

The package lives under `src/` rather than at the repo root — this keeps the installed package isolated from the project's own files (tests, config), so you can't accidentally import an uninstalled version of the code just because you happen to be running Python from the repo root.

## Contributing

- `main` is protected — no direct commits. All work happens on a branch and comes back in through a reviewed Pull Request.
- Branch names follow `<type>-<short-description>`, e.g. `feature-add-payment-model`, `fix-booking-date-bug`. Allowed types: `feature`, `fix`, `chore`, `docs`.
- One thing per branch/PR — don't mix an unrelated fix into a feature branch.
- PRs need at least one approval before merging, and merge as a single squashed commit onto `main`.

See [#5](https://github.com/BANBAR1/Parking_Reservation/issues/5) for the full branching workflow.

## Hourly rates

Current hourly rates are stored in the PostgreSQL `rates` table, one row per spot type. The migration inserts the starting rates. To change a rate, run an `UPDATE` against the app's database. For example, to set the disabled-spot rate to 1.50 per hour:

```bash
docker compose exec db psql -U roman -d parking -c "UPDATE rates SET hourly_rate = 1.50 WHERE spot_type = 'DISABLED'"
```

The next booking for that spot type uses the updated rate. Each booking saves its hourly rate and total when it is created, so changing a rate does not change existing bookings.

## Booking timezones

Booking times represent instants and are stored and compared in UTC. Interpret local booking times using the parking lot's IANA timezone, and convert UTC times back to that timezone only when displaying them. Do not use the server's local timezone to interpret booking times.
