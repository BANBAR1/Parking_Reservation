from dataclasses import dataclass, field

import psycopg

from parking_reservation.models import Booking, BookingStatus, Driver, LotCollection, Vehicle


@dataclass
class PostgresBookingRepository:
    database_url: str
    lots: LotCollection
    _connection: psycopg.Connection = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._connection = psycopg.connect(self.database_url, autocommit=True)

    def all(self) -> list[Booking]:
        rows = self._connection.execute("""
            SELECT
                id, spot_id, license_plate, driver,
                start_time, end_time, hourly_rate, total, status
            FROM bookings
            """).fetchall()

        spots_by_id = {
            spot.id: (lot, spot) for lot in self.lots.lots().values() for spot in lot.spots
        }
        bookings: list[Booking] = []
        for row in rows:
            (
                booking_id,
                spot_id,
                license_plate,
                driver_name,
                start_time,
                end_time,
                hourly_rate,
                total,
                status,
            ) = row

            lot, spot = spots_by_id[spot_id]
            bookings.append(
                Booking(
                    id=booking_id,
                    lot=lot,
                    spot=spot,
                    vehicle=Vehicle(
                        license_plate=license_plate,
                        driver=Driver(name=driver_name),
                    ),
                    start_time=start_time,
                    end_time=end_time,
                    hourly_rate=hourly_rate,
                    total=total,
                    status=BookingStatus(status),
                )
            )

        return bookings

    def add(self, booking: Booking) -> None:
        self._connection.execute(
            """
            INSERT INTO bookings (
                id, spot_id, license_plate, driver,
                start_time, end_time, hourly_rate, total, status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                booking.id,
                booking.spot.id,
                booking.vehicle.license_plate,
                booking.vehicle.driver.name,
                booking.start_time,
                booking.end_time,
                booking.hourly_rate,
                booking.total,
                booking.status.value,
            ),
        )

    def update(self, booking: Booking) -> None:
        self._connection.execute(
            "UPDATE bookings SET status = %s WHERE id = %s",
            (booking.status.value, booking.id),
        )
