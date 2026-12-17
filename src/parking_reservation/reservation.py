from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol

from parking_reservation.errors import (
    BookingCancellationError,
    BookingNotFoundError,
    BookingTimeInPastError,
    LotIsNotOpenError,
    RateNotFoundError,
    SpotAlreadyBookedError,
    SpotOutOfServiceError,
)
from parking_reservation.models import (
    Booking,
    BookingStatus,
    LotStatus,
    ParkingLot,
    ParkingSpot,
    SpotType,
    Vehicle,
)
from parking_reservation.pricing import rule_for
from parking_reservation.timekeeping import as_utc_from


class BookingRepository(Protocol):
    def all(self) -> list[Booking]: ...

    def add(self, booking: Booking) -> None: ...

    def update(self, booking: Booking) -> None: ...


class RateRepository(Protocol):
    def rate_for(self, spot_type: SpotType) -> Decimal: ...


@dataclass
class InMemoryBookingRepository:
    _bookings: list[Booking] = field(default_factory=list[Booking])

    def all(self) -> list[Booking]:
        return self._bookings.copy()

    def add(self, booking: Booking) -> None:
        self._bookings.append(booking)

    def update(self, booking: Booking) -> None:
        pass


@dataclass(frozen=True)
class InMemoryRateRepository:
    _rates: dict[SpotType, Decimal]

    def rate_for(self, spot_type: SpotType) -> Decimal:
        try:
            return self._rates[spot_type]
        except KeyError:
            raise RateNotFoundError(
                f"There is no hourly rate for spot type {spot_type.value}"
            ) from None


@dataclass(frozen=True)
class BookingRequest:
    lot: ParkingLot
    spot: ParkingSpot
    vehicle: Vehicle
    start_time: datetime
    end_time: datetime

    def __post_init__(self) -> None:
        zone = self.lot.location.timezone
        object.__setattr__(self, "start_time", as_utc_from(self.start_time, zone, "start_time"))
        object.__setattr__(self, "end_time", as_utc_from(self.end_time, zone, "end_time"))


@dataclass
class ReservationService:
    storage: BookingRepository
    rates: RateRepository
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)

    @property
    def bookings(self) -> list[Booking]:
        return self.storage.all()

    def reserve(self, request: BookingRequest) -> Booking:
        lot = request.lot
        spot = request.spot
        vehicle = request.vehicle
        start_time = request.start_time
        end_time = request.end_time
        rate = self.rates.rate_for(spot.type)
        rule = rule_for(spot.type)
        total = rule.calculate(rate=rate, duration=end_time - start_time)

        booking = Booking(
            lot=lot,
            spot=spot,
            vehicle=vehicle,
            start_time=start_time,
            end_time=end_time,
            hourly_rate=rate,
            total=total,
        )

        self._validate_request(request)
        self.storage.add(booking)

        return booking

    def cancel(self, booking: Booking) -> None:
        for held_booking in self.storage.all():
            if held_booking.id == booking.id:
                if held_booking.status is BookingStatus.CANCELLED:
                    raise BookingCancellationError("Cannot cancel already cancelled booking")
                if held_booking.end_time <= self.clock():
                    raise BookingCancellationError("Cannot cancel already completed booking")
                held_booking.cancel()
                self.storage.update(held_booking)
                return
        raise BookingNotFoundError

    def _validate_request(self, request: BookingRequest) -> None:
        lot = request.lot
        spot = request.spot
        start_time = request.start_time
        end_time = request.end_time
        date_now = self.clock()

        if lot.status is not LotStatus.OPEN:
            raise LotIsNotOpenError

        if not any(available_spot.id == spot.id for available_spot in lot.available_spots):
            raise SpotOutOfServiceError

        if start_time < date_now:
            raise BookingTimeInPastError

        matched_bookings = [
            booking
            for booking in self.storage.all()
            if spot.id == booking.spot.id and booking.status is not BookingStatus.CANCELLED
        ]

        for booking in matched_bookings:
            if start_time < booking.end_time and end_time > booking.start_time:
                raise SpotAlreadyBookedError
