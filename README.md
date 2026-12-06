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

## Hourly rate location

The hourly rate is captured on the Booking at creation time rather than looked up later when the cost is calculated. That freezes the price the driver agreed to, so a later change to the default rates cannot silently rewrite an existing booking.

## Booking timezones

Booking times represent instants and are stored and compared in UTC. Interpret local booking times using the parking lot's IANA timezone, and convert UTC times back to that timezone only when displaying them. Do not use the server's local timezone to interpret booking times.
