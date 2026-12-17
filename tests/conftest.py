from decimal import Decimal
from zoneinfo import ZoneInfo

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from testcontainers.community.postgres import PostgresContainer

from parking_reservation.models import (
    Driver,
    Location,
    LocationType,
    LotStatus,
    LotType,
    ParkingLot,
    ParkingSpot,
    SpotStatus,
    SpotType,
    Vehicle,
)
from parking_reservation.reservation import InMemoryRateRepository

OSLO = ZoneInfo("Europe/Oslo")


@pytest.fixture
def vehicle():
    return Vehicle(license_plate="WZ12345", driver=Driver(name="Andrii"))


@pytest.fixture
def location():
    return Location(type=LocationType.RESIDENTIAL, address="Oslo", timezone=OSLO)


@pytest.fixture
def spot():
    return ParkingSpot(
        number=1,
        status=SpotStatus.AVAILABLE,
        type=SpotType.GENERAL,
    )


@pytest.fixture
def rates():
    return InMemoryRateRepository(
        {
            SpotType.GENERAL: Decimal("2.50"),
            SpotType.DISABLED: Decimal("1.00"),
            SpotType.ELECTRIC_VEHICLES: Decimal("3.50"),
            SpotType.MANAGEMENT: Decimal("0.00"),
            SpotType.WORKERS: Decimal("0.00"),
            SpotType.VISITORS: Decimal("0.00"),
        }
    )


@pytest.fixture
def make_lot(request):
    default_location = request.getfixturevalue("location")

    def make(*spots, number=1, status=LotStatus.OPEN, location=None):
        return ParkingLot(
            number=number,
            status=status,
            type=LotType.PUBLIC,
            location=location if location is not None else default_location,
            spots=list(spots),
        )

    return make


@pytest.fixture(scope="session")
def database_url():
    with PostgresContainer("postgres:18.6", driver=None) as postgres:
        url = postgres.get_connection_url()
        config = Config("alembic.ini")
        config.attributes["database_url"] = url
        command.upgrade(config, "head")
        yield url


@pytest.fixture
def connection(database_url):
    with psycopg.connect(database_url, autocommit=True, connect_timeout=5) as connection:
        yield connection


@pytest.fixture
def restore_rates(connection):
    saved = connection.execute("SELECT spot_type, hourly_rate FROM rates").fetchall()
    yield
    connection.execute("DELETE FROM rates")
    for spot_type, hourly_rate in saved:
        connection.execute(
            "INSERT INTO rates (spot_type, hourly_rate) VALUES (%s, %s)",
            (spot_type, hourly_rate),
        )


@pytest.fixture
def empty_database(connection):
    connection.execute("TRUNCATE bookings, spots, lots")
