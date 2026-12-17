from dataclasses import dataclass, field
from uuid import UUID
from zoneinfo import ZoneInfo

import psycopg

from parking_reservation.models import (
    Location,
    LocationType,
    LotCollection,
    LotStatus,
    LotType,
    ParkingLot,
    ParkingSpot,
    SpotStatus,
    SpotType,
)


@dataclass
class PostgresLotRepository:
    database_url: str
    _connection: psycopg.Connection = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._connection = psycopg.connect(self.database_url, autocommit=True)

    def all(self) -> LotCollection:
        lot_rows = self._connection.execute(
            """
            SELECT id, number, status, type, location_type, address, timezone, location_name
            FROM lots
            """
        ).fetchall()

        lots = LotCollection()
        lots_by_id: dict[UUID, ParkingLot] = {}
        for (
            lot_id,
            number,
            status,
            lot_type,
            location_type,
            address,
            timezone,
            location_name,
        ) in lot_rows:
            lot = ParkingLot(
                id=lot_id,
                number=number,
                status=LotStatus(status),
                type=LotType(lot_type),
                location=Location(
                    type=LocationType(location_type),
                    address=address,
                    timezone=ZoneInfo(timezone),
                    name=location_name,
                ),
            )
            lots.add(lot)
            lots_by_id[lot.id] = lot

        spot_rows = self._connection.execute(
            """
            SELECT id, lot_id, number, status, type, floor
            FROM spots
            ORDER BY number
            """
        ).fetchall()

        for spot_id, lot_id, number, status, spot_type, floor in spot_rows:
            lots_by_id[lot_id].add_spot(
                ParkingSpot(
                    id=spot_id,
                    number=number,
                    status=SpotStatus(status),
                    type=SpotType(spot_type),
                    floor=floor,
                )
            )

        return lots

    def add(self, lot: ParkingLot) -> None:
        self._connection.execute(
            """
            INSERT INTO lots (
                id, number, status, type, location_type, address, timezone, location_name
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT DO NOTHING
            """,
            (
                lot.id,
                lot.number,
                lot.status.value,
                lot.type.value,
                lot.location.type.value,
                lot.location.address,
                lot.location.timezone.key,
                lot.location.name,
            ),
        )

        for spot in lot.spots:
            self._connection.execute(
                """
                INSERT INTO spots (id, lot_id, number, status, type, floor)
                SELECT %s, id, %s, %s, %s, %s
                FROM lots
                WHERE number = %s
                ON CONFLICT DO NOTHING
                """,
                (
                    spot.id,
                    spot.number,
                    spot.status.value,
                    spot.type.value,
                    spot.floor,
                    lot.number,
                ),
            )
