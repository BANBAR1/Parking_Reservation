from datetime import UTC, datetime, timedelta
from decimal import Decimal

import psycopg
import pytest
from alembic import command
from alembic.config import Config

from parking_reservation.errors import RateNotFoundError, SpotAlreadyBookedError
from parking_reservation.models import (
    Booking,
    BookingStatus,
    Driver,
    ParkingSpot,
    SpotStatus,
    SpotType,
    Vehicle,
)
from parking_reservation.reservation import (
    BookingRequest,
    ReservationService,
)
from parking_reservation.storage.postgres.bookings import PostgresBookingRepository
from parking_reservation.storage.postgres.lots import PostgresLotRepository
from parking_reservation.storage.postgres.rates import PostgresRateRepository

NOW = datetime(2026, 1, 1, tzinfo=UTC)
BOOKING_START = datetime(2027, 3, 2, 8, tzinfo=UTC)

pytestmark = pytest.mark.usefixtures("empty_database")


@pytest.fixture
def lots(make_lot, spot, database_url):
    lot = make_lot(spot, number=32)
    lot_repository = PostgresLotRepository(database_url)
    lot_repository.add(lot)
    return lot_repository.all()


@pytest.fixture
def make_storage(database_url):
    def create(lots):
        return PostgresBookingRepository(database_url, lots)

    return create


def make_request(lot, spot, vehicle, start=BOOKING_START):
    return BookingRequest(
        lot=lot,
        spot=spot,
        vehicle=vehicle,
        start_time=start.astimezone(lot.location.timezone),
        end_time=(start + timedelta(hours=2)).astimezone(lot.location.timezone),
    )


@pytest.fixture
def make_service(database_url):
    def create(storage):
        return ReservationService(
            storage=storage,
            rates=PostgresRateRepository(database_url),
            clock=lambda: NOW,
        )

    return create


def test_database_answers(connection):
    assert connection.execute("SELECT 1").fetchone() == (1,)


def test_every_spot_type_has_a_rate(database_url):
    repository = PostgresRateRepository(database_url)

    for spot_type in SpotType:
        assert isinstance(repository.rate_for(spot_type), Decimal)


def test_missing_rate_raises_with_spot_type_name(connection, database_url, restore_rates):
    connection.execute("DELETE FROM rates WHERE spot_type = %s", (SpotType.VISITORS.value,))

    with pytest.raises(
        RateNotFoundError,
        match="There is no hourly rate for spot type VISITORS",
    ):
        PostgresRateRepository(database_url).rate_for(SpotType.VISITORS)


def test_database_rejects_negative_rate(connection, restore_rates):
    with pytest.raises(psycopg.errors.CheckViolation):
        connection.execute(
            "UPDATE rates SET hourly_rate = %s WHERE spot_type = %s",
            (Decimal("-1.00"), SpotType.GENERAL.value),
        )


def test_database_rejects_duplicate_rate_for_spot_type(connection, restore_rates):
    with pytest.raises(psycopg.errors.UniqueViolation):
        connection.execute(
            "INSERT INTO rates (spot_type, hourly_rate) VALUES (%s, %s)",
            (SpotType.GENERAL.value, Decimal("9.99")),
        )


def test_rate_change_applies_to_next_booking_only(
    connection, make_service, make_storage, lots, vehicle, spot, restore_rates
):
    lot = lots.get(32)
    service = make_service(make_storage(lots))
    connection.execute(
        "UPDATE rates SET hourly_rate = %s WHERE spot_type = %s",
        (Decimal("1.25"), spot.type.value),
    )
    first = service.reserve(make_request(lot, spot, vehicle))

    connection.execute(
        "UPDATE rates SET hourly_rate = %s WHERE spot_type = %s",
        (Decimal("2.50"), spot.type.value),
    )
    second = service.reserve(
        make_request(lot, spot, vehicle, start=BOOKING_START + timedelta(days=1))
    )

    restored_by_id = {booking.id: booking for booking in make_storage(lots).all()}
    assert (restored_by_id[first.id].hourly_rate, restored_by_id[first.id].total) == (
        Decimal("1.25"),
        Decimal("2.50"),
    )
    assert (restored_by_id[second.id].hourly_rate, restored_by_id[second.id].total) == (
        Decimal("2.50"),
        Decimal("5.00"),
    )


def test_new_database_has_no_bookings(make_storage, lots):
    storage = make_storage(lots)

    assert storage.all() == []


def test_reserved_booking_round_trips_through_another_storage(
    make_service, make_storage, lots, vehicle, spot
):
    lot = lots.get(32)
    booking = make_service(make_storage(lots)).reserve(make_request(lot, spot, vehicle))

    restored = make_storage(lots).all()[0]

    assert vars(restored) == vars(booking)


def test_money_keeps_two_decimal_places(make_storage, lots, vehicle, spot):
    lot = lots.get(32)
    booking = Booking(
        lot=lot,
        spot=spot,
        vehicle=vehicle,
        start_time=BOOKING_START,
        end_time=BOOKING_START + timedelta(hours=2),
        hourly_rate=Decimal("2.50"),
        total=Decimal("5.00"),
    )
    storage = make_storage(lots)
    storage.add(booking)

    restored = make_storage(lots).all()[0]

    assert str(restored.total) == "5.00"


def test_cancelling_one_booking_only_updates_that_booking(
    make_service, make_storage, lots, vehicle, spot
):
    service = make_service(make_storage(lots))
    lot = lots.get(32)
    first = service.reserve(make_request(lot, spot, vehicle))
    second = service.reserve(
        make_request(lot, spot, vehicle, start=BOOKING_START + timedelta(days=1))
    )

    service.cancel(first)

    restored = make_storage(lots).all()
    statuses = {booking.id: booking.status for booking in restored}
    assert statuses == {
        first.id: BookingStatus.CANCELLED,
        second.id: BookingStatus.ACTIVE,
    }


def test_second_app_sees_and_rejects_an_existing_booking(
    make_service, make_storage, lots, vehicle, spot
):
    lot = lots.get(32)
    first_service = make_service(make_storage(lots))
    second_service = make_service(make_storage(lots))
    first_service.reserve(make_request(lot, spot, vehicle))

    with pytest.raises(SpotAlreadyBookedError):
        second_service.reserve(make_request(lot, spot, vehicle))


@pytest.mark.parametrize(
    ("driver_name", "license_plate"),
    [
        ("O'Brien", "AA1111"),
        ("Ann", "AA1', 'Ann', 5.00"),
    ],
)
def test_text_values_are_saved_exactly(
    make_service, make_storage, lots, vehicle, spot, driver_name, license_plate
):
    lot = lots.get(32)
    special_vehicle = Vehicle(
        license_plate=license_plate,
        driver=Driver(name=driver_name),
    )
    make_service(make_storage(lots)).reserve(make_request(lot, spot, special_vehicle))

    restored = make_storage(lots).all()[0]

    assert restored.vehicle.driver.name == driver_name
    assert restored.vehicle.license_plate == license_plate


def test_adding_the_same_booking_twice_is_rejected(make_service, make_storage, lots, vehicle, spot):
    lot = lots.get(32)
    booking = make_service(make_storage(lots)).reserve(make_request(lot, spot, vehicle))
    storage = make_storage(lots)

    with pytest.raises(psycopg.errors.UniqueViolation):
        storage.add(booking)

    assert len(storage.all()) == 1


def test_database_rejects_booking_for_unknown_spot(make_lot, make_storage, lots, vehicle):
    unknown_spot = ParkingSpot(
        number=1,
        status=SpotStatus.AVAILABLE,
        type=SpotType.GENERAL,
    )
    unknown_lot = make_lot(unknown_spot, number=99)
    booking = Booking(
        lot=unknown_lot,
        spot=unknown_spot,
        vehicle=vehicle,
        start_time=BOOKING_START,
        end_time=BOOKING_START + timedelta(hours=2),
        hourly_rate=Decimal("2.50"),
        total=Decimal("5.00"),
    )

    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        make_storage(lots).add(booking)


def test_booking_follows_spot_when_spot_numbers_swap(
    make_service, make_lot, make_storage, vehicle, database_url, connection
):
    spot_6 = ParkingSpot(number=6, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    spot_7 = ParkingSpot(number=7, status=SpotStatus.AVAILABLE, type=SpotType.DISABLED)
    lot_repository = PostgresLotRepository(database_url)
    lot_repository.add(make_lot(spot_6, spot_7, number=32))
    lots = lot_repository.all()
    lot = lots.get(32)
    booking_spot = lot.get_spot(6)
    make_service(make_storage(lots)).reserve(make_request(lot, booking_spot, vehicle))

    connection.execute(
        "UPDATE spots SET number = number + 100 WHERE lot_id = %s",
        (lot.id,),
    )
    connection.execute(
        """
        UPDATE spots
        SET number = CASE number WHEN 106 THEN 7 WHEN 107 THEN 6 END
        WHERE lot_id = %s
        """,
        (lot.id,),
    )

    updated_lots = lot_repository.all()
    restored_booking = make_storage(updated_lots).all()[0]

    assert restored_booking.spot.id == booking_spot.id
    assert restored_booking.spot.number == 7


def test_migration_downgrades_and_upgrades(connection, database_url):
    config = Config("alembic.ini")
    config.attributes["database_url"] = database_url

    command.downgrade(config, "base")
    for table in ("bookings", "lots", "rates", "spots"):
        assert connection.execute("SELECT to_regclass(%s)", (f"public.{table}",)).fetchone() == (
            None,
        )

    command.upgrade(config, "head")
    tables = {
        row[0]
        for row in connection.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        ).fetchall()
    }
    assert {"alembic_version", "bookings", "lots", "rates", "spots"} <= tables
