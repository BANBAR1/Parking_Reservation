from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from parking_reservation.errors import (
    InvalidTimezoneError,
    ReversedBookingTimeError,
    SpotIsNotInGivenLotError,
)
from parking_reservation.models import (
    Booking,
    BookingStatus,
    ParkingSpot,
    SpotStatus,
    SpotType,
)
from parking_reservation.pricing import rule_for


def _calculate_total(rates, spot_type, duration):
    return rule_for(spot_type).calculate(rate=rates.rate_for(spot_type), duration=duration)


def test_total_cost_for_a_general_spot(rates, location, vehicle, make_lot):
    spot = ParkingSpot(number=12, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)

    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=datetime(2026, 9, 1, 9, 0, tzinfo=location.timezone),
        end_time=datetime(2026, 9, 1, 12, 30, tzinfo=location.timezone),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(hours=3, minutes=30)),
    )

    assert booking.duration_hours() == Decimal("3.50")
    assert booking.total == Decimal("8.75")


@pytest.mark.parametrize(
    ("spot_type", "expected_cost"),
    [
        (SpotType.GENERAL, Decimal("5.00")),
        (SpotType.DISABLED, Decimal("2.00")),
        (SpotType.ELECTRIC_VEHICLES, Decimal("7.00")),
        (SpotType.MANAGEMENT, Decimal("0.00")),
        (SpotType.WORKERS, Decimal("0.00")),
        (SpotType.VISITORS, Decimal("0.00")),
    ],
)
def test_cost_follows_the_spot_type(rates, location, vehicle, spot_type, expected_cost, make_lot):
    spot = ParkingSpot(number=1, status=SpotStatus.AVAILABLE, type=spot_type)

    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=datetime(2026, 9, 1, 9, 0, tzinfo=location.timezone),
        end_time=datetime(2026, 9, 1, 11, 0, tzinfo=location.timezone),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(hours=2)),
    )

    assert booking.total == expected_cost


def test_short_stay_on_an_ev_spot(rates, location, vehicle, make_lot):
    spot = ParkingSpot(number=7, status=SpotStatus.AVAILABLE, type=SpotType.ELECTRIC_VEHICLES)
    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=datetime(2026, 9, 1, 9, 0, tzinfo=location.timezone),
        end_time=datetime(2026, 9, 1, 9, 12, tzinfo=location.timezone),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(minutes=12)),
    )

    assert booking.total == Decimal("0.70")


def test_duration_counts_elapsed_time_across_spring_forward(rates, location, vehicle, make_lot):
    oslo = ZoneInfo("Europe/Oslo")
    spot = ParkingSpot(number=12, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=datetime(2027, 3, 28, 1, 30, tzinfo=oslo),
        end_time=datetime(2027, 3, 28, 3, 30, tzinfo=oslo),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(hours=1)),
    )

    assert booking.duration_hours() == Decimal("1.00")
    assert booking.total == Decimal("2.50")


def test_direct_booking_rejects_naive_start_time(rates, location, vehicle, make_lot):
    spot = ParkingSpot(number=12, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    with pytest.raises(InvalidTimezoneError, match="start_time must be timezone-aware"):
        Booking(
            lot=make_lot(spot),
            spot=spot,
            vehicle=vehicle,
            start_time=datetime(2027, 5, 1, 9, 0),
            end_time=datetime(2027, 5, 1, 10, 0),
            hourly_rate=rates.rate_for(spot.type),
            total=Decimal("0.00"),
        )


def test_vehicle_cannot_be_changed_after_creation(vehicle):
    with pytest.raises(FrozenInstanceError):
        vehicle.license_plate = "XX99999"


def test_direct_booking_rejects_end_before_start(rates, location, vehicle, spot, make_lot):
    with pytest.raises(ReversedBookingTimeError):
        Booking(
            lot=make_lot(spot),
            spot=spot,
            vehicle=vehicle,
            start_time=datetime(2026, 9, 1, 10, 0, tzinfo=location.timezone),
            end_time=datetime(2026, 9, 1, 9, 0, tzinfo=location.timezone),
            hourly_rate=rates.rate_for(spot.type),
            total=Decimal("0.00"),
        )


def test_direct_booking_rejects_spot_from_another_lot(rates, location, vehicle, make_lot):
    lot_spot = ParkingSpot(number=1, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    foreign_spot = ParkingSpot(number=2, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)

    with pytest.raises(SpotIsNotInGivenLotError):
        Booking(
            lot=make_lot(lot_spot),
            spot=foreign_spot,
            vehicle=vehicle,
            start_time=datetime(2026, 9, 1, 9, 0, tzinfo=location.timezone),
            end_time=datetime(2026, 9, 1, 10, 0, tzinfo=location.timezone),
            hourly_rate=rates.rate_for(foreign_spot.type),
            total=Decimal("0.00"),
        )


def test_booking_cost_rounds_up(rates, location, vehicle, make_lot):
    spot = ParkingSpot(number=7, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=datetime(2026, 9, 1, 9, 0, tzinfo=location.timezone),
        end_time=datetime(2026, 9, 1, 9, 13, tzinfo=location.timezone),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(minutes=13)),
    )

    assert booking.total == Decimal("0.55")


def test_daily_cap_pricing_under_cap_is_correct(rates, location, vehicle, make_lot):
    spot = ParkingSpot(number=7, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=datetime(2026, 9, 1, 9, 20, tzinfo=location.timezone),
        end_time=datetime(2026, 9, 1, 11, 20, tzinfo=location.timezone),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(hours=2)),
    )

    assert booking.total == Decimal("5")


def test_daily_cap_pricing_at_cap_charges_once(rates, location, vehicle, make_lot):
    spot = ParkingSpot(number=7, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=datetime(2026, 9, 1, 9, 20, tzinfo=location.timezone),
        end_time=datetime(2026, 9, 1, 15, 20, tzinfo=location.timezone),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(hours=6)),
    )

    assert booking.total == Decimal("15")


def test_daily_cap_pricing_just_past_cap_charges_the_cap(rates, location, vehicle, make_lot):
    spot = ParkingSpot(number=7, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=datetime(2026, 9, 1, 9, 20, tzinfo=location.timezone),
        end_time=datetime(2026, 9, 1, 15, 21, tzinfo=location.timezone),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(hours=6, minutes=1)),
    )

    assert booking.total == Decimal("15.00")


def test_daily_cap_pricing_over_cap_limits_charge(rates, location, vehicle, make_lot):
    spot = ParkingSpot(number=7, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=datetime(2026, 9, 1, 9, 20, tzinfo=location.timezone),
        end_time=datetime(2026, 9, 2, 6, 20, tzinfo=location.timezone),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(hours=21)),
    )

    assert booking.total == Decimal("15")


def test_daily_cap_pricing_over_cap_includes_over_24_hours(rates, location, vehicle, make_lot):
    spot = ParkingSpot(number=7, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=datetime(2026, 9, 1, 9, 20, tzinfo=location.timezone),
        end_time=datetime(2026, 9, 3, 12, 20, tzinfo=location.timezone),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(hours=51)),
    )

    assert booking.total == Decimal("37.5")


def test_same_duration_bookings_at_different_rates_have_exact_cost_difference(
    rates, location, vehicle, make_lot
):
    spot1 = ParkingSpot(number=7, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    booking1 = Booking(
        lot=make_lot(spot1),
        spot=spot1,
        vehicle=vehicle,
        start_time=datetime(2026, 9, 1, 9, 20, tzinfo=location.timezone),
        end_time=datetime(2026, 9, 3, 12, 20, tzinfo=location.timezone),
        hourly_rate=rates.rate_for(spot1.type),
        total=_calculate_total(rates, spot1.type, timedelta(hours=51)),
    )

    spot2 = ParkingSpot(number=7, status=SpotStatus.AVAILABLE, type=SpotType.DISABLED)
    booking2 = Booking(
        lot=make_lot(spot2),
        spot=spot2,
        vehicle=vehicle,
        start_time=datetime(2026, 9, 1, 9, 20, tzinfo=location.timezone),
        end_time=datetime(2026, 9, 3, 12, 20, tzinfo=location.timezone),
        hourly_rate=rates.rate_for(spot2.type),
        total=_calculate_total(rates, spot2.type, timedelta(hours=51)),
    )

    assert booking1.total - booking2.total == Decimal("4.50")


def test_duration_is_not_rounded(rates, location, vehicle, make_lot):
    spot = ParkingSpot(number=7, status=SpotStatus.AVAILABLE, type=SpotType.GENERAL)
    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=datetime(2026, 9, 1, 9, 0, tzinfo=location.timezone),
        end_time=datetime(2026, 9, 1, 9, 20, tzinfo=location.timezone),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(minutes=20)),
    )

    assert booking.duration_hours() == Decimal(1) / 3


def test_booking_status_changes_when_cancelled(rates, location, vehicle, make_lot, spot):
    start = datetime(2027, 3, 1, 10, 0, tzinfo=location.timezone)
    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=start,
        end_time=start + timedelta(hours=1),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(hours=1)),
    )

    assert booking.status is BookingStatus.ACTIVE

    booking.cancel()

    assert booking.status is BookingStatus.CANCELLED


def test_bookings_with_same_id_are_equal_and_bookings_with_new_ids_are_not(
    rates, location, vehicle, make_lot, spot
):
    start = datetime(2027, 3, 1, 10, 0, tzinfo=location.timezone)
    booking = Booking(
        lot=make_lot(spot),
        spot=spot,
        vehicle=vehicle,
        start_time=start,
        end_time=start + timedelta(hours=1),
        hourly_rate=rates.rate_for(spot.type),
        total=_calculate_total(rates, spot.type, timedelta(hours=1)),
    )
    same_id_with_changed_data = replace(booking, total=booking.total + Decimal("1.00"))
    same_data_with_new_id = replace(booking, id=uuid4())

    assert same_id_with_changed_data == booking
    assert same_data_with_new_id != booking
