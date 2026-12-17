from datetime import datetime

from parking_reservation.config import database_url
from parking_reservation.errors import ReservationError
from parking_reservation.models import Driver, SpotType, Vehicle
from parking_reservation.reservation import BookingRequest, ReservationService
from parking_reservation.storage.postgres.bookings import PostgresBookingRepository
from parking_reservation.storage.postgres.lots import PostgresLotRepository
from parking_reservation.storage.postgres.rates import PostgresRateRepository


def main() -> None:
    url = database_url()
    lots = PostgresLotRepository(url).all()
    lot = lots.get(32)
    spot = next(
        (candidate for candidate in lot.available_spots if candidate.type is SpotType.DISABLED),
        None,
    )
    if spot is None:
        raise RuntimeError(f"Parking lot {lot.number} has no available disabled spot for the demo")

    driver = Driver(name="Andrii")
    vehicle = Vehicle(license_plate="WZ12345", driver=driver)
    service = ReservationService(
        storage=PostgresBookingRepository(url, lots), rates=PostgresRateRepository(url)
    )
    print(f"Restored bookings: {len(service.bookings)}")
    start_time = datetime(2127, 9, 20, 0, 0, tzinfo=lot.location.timezone)
    end_time = datetime(2127, 9, 20, 0, 20, tzinfo=lot.location.timezone)
    booking_request = BookingRequest(
        lot=lot,
        spot=spot,
        vehicle=vehicle,
        start_time=start_time,
        end_time=end_time,
    )

    booking = service.reserve(booking_request)

    print(f"Created booking for spot {booking.spot.number}")
    print(f"Duration: {booking.duration_hours():.2f} h")
    print(f"Cost: {booking.total}")

    try:
        service.reserve(booking_request)
    except ReservationError as error:
        print(f"Overlapping booking rejected: {error}")

    service.cancel(booking)
    print(f"Bookings after cancellation: {len(service.bookings)}")


if __name__ == "__main__":
    main()
