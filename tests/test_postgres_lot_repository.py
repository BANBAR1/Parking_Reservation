from dataclasses import replace
from uuid import uuid4

import psycopg
import pytest

from parking_reservation.models import (
    LocationType,
    LotStatus,
    LotType,
    ParkingLot,
    ParkingSpot,
    SpotStatus,
    SpotType,
)
from parking_reservation.storage.postgres.lots import PostgresLotRepository

pytestmark = pytest.mark.usefixtures("empty_database")


@pytest.fixture
def lot_repository(database_url):
    return PostgresLotRepository(database_url)


def test_first_database_read_has_no_lots(lot_repository):
    assert lot_repository.all().lots() == {}


def test_lot_and_spots_round_trip_with_ids_and_all_fields(lot_repository, location):
    location = replace(location, type=LocationType.AIRPORT, name="Terminal parking")
    later_spot = ParkingSpot(
        number=8,
        status=SpotStatus.OUT_OF_SERVICE,
        type=SpotType.MANAGEMENT,
        floor=3,
    )
    earlier_spot = ParkingSpot(
        number=2,
        status=SpotStatus.AVAILABLE,
        type=SpotType.ELECTRIC_VEHICLES,
    )
    lot = ParkingLot(
        number=32,
        status=LotStatus.UNDER_MAINTENANCE,
        type=LotType.PRIVATE,
        location=location,
        spots=[later_spot, earlier_spot],
    )
    lot_repository.add(lot)

    restored = lot_repository.all().get(lot.number)

    expected_lot = vars(lot).copy()
    actual_lot = vars(restored).copy()
    expected_spots = expected_lot.pop("_spots")
    actual_spots = actual_lot.pop("_spots")
    assert actual_lot == expected_lot
    assert [spot.number for spot in actual_spots] == [2, 8]
    expected_spots_by_id = {spot.id: spot for spot in expected_spots}
    for actual_spot in actual_spots:
        assert vars(actual_spot) == vars(expected_spots_by_id[actual_spot.id])


def test_adding_fresh_copy_keeps_original_lot_and_spot_ids(lot_repository, location, make_lot):
    original_spot = ParkingSpot(
        number=1,
        status=SpotStatus.AVAILABLE,
        type=SpotType.GENERAL,
        floor=1,
    )
    original_lot = make_lot(original_spot, number=32, location=replace(location, name="North"))
    lot_repository.add(original_lot)
    before = lot_repository.all().get(32)

    fresh_spot = ParkingSpot(
        number=1,
        status=SpotStatus.OUT_OF_SERVICE,
        type=SpotType.DISABLED,
        floor=4,
    )
    fresh_lot = ParkingLot(
        number=32,
        status=LotStatus.CLOSED,
        type=LotType.PRIVATE,
        location=replace(location, name="Changed"),
        spots=[fresh_spot],
    )
    lot_repository.add(fresh_lot)
    after = lot_repository.all().get(32)

    assert after.id == before.id
    assert vars(after) == vars(before)
    assert vars(after.spots[0]) == vars(before.spots[0])


def test_database_rejects_duplicate_lot_number(lot_repository, connection, make_lot, spot):
    lot = make_lot(spot, number=32)
    lot_repository.add(lot)

    with pytest.raises(psycopg.errors.UniqueViolation):
        connection.execute(
            """
            INSERT INTO lots (id, number, status, type, location_type, address, timezone)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                uuid4(),
                lot.number,
                lot.status.value,
                lot.type.value,
                lot.location.type.value,
                lot.location.address,
                lot.location.timezone.key,
            ),
        )


def test_database_rejects_duplicate_spot_number_in_same_lot(
    lot_repository, connection, make_lot, spot
):
    lot = make_lot(spot, number=32)
    lot_repository.add(lot)

    with pytest.raises(psycopg.errors.UniqueViolation):
        connection.execute(
            """
            INSERT INTO spots (id, lot_id, number, status, type)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (uuid4(), lot.id, spot.number, spot.status.value, spot.type.value),
        )


def test_database_allows_same_spot_number_in_different_lots(lot_repository, make_lot, location):
    first_spot = ParkingSpot(number=1, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    second_spot = ParkingSpot(number=1, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    lot_repository.add(make_lot(first_spot, number=32))
    lot_repository.add(make_lot(second_spot, number=63, location=location))

    lots = lot_repository.all()

    assert lots.get(32).get_spot(1).id == first_spot.id
    assert lots.get(63).get_spot(1).id == second_spot.id


def test_database_rejects_spot_with_unknown_lot_id(connection):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        connection.execute(
            """
            INSERT INTO spots (id, lot_id, number, status, type)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (uuid4(), uuid4(), 1, SpotStatus.AVAILABLE.value, SpotType.GENERAL.value),
        )
