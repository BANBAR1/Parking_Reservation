from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_UP, Decimal
from typing import Protocol

from parking_reservation.models.parking import SpotType
from parking_reservation.timekeeping import get_hours


class PricingRule(Protocol):
    def calculate(self, rate: Decimal, duration: timedelta) -> Decimal: ...


@dataclass(frozen=True)
class HourlyPricingRule:
    def calculate(self, rate: Decimal, duration: timedelta) -> Decimal:
        duration_hours = get_hours(duration)
        return (rate * duration_hours).quantize(Decimal("0.01"), ROUND_UP)


@dataclass(frozen=True)
class DailyCapPricing:
    daily_cap: Decimal = Decimal("15.00")

    def calculate(self, rate: Decimal, duration: timedelta) -> Decimal:
        remaining = duration
        price = Decimal("0.00")
        period = timedelta(hours=24)

        while remaining > timedelta(0):
            chunk = min(remaining, period)
            hourly_charge = HourlyPricingRule().calculate(rate=rate, duration=chunk)
            price += min(hourly_charge, self.daily_cap)
            remaining -= chunk

        return price


@dataclass(frozen=True)
class FreePricingRule:
    def calculate(self, rate: Decimal, duration: timedelta) -> Decimal:
        return Decimal("0.00")


DEFAULT_PRICING_RULES: dict[SpotType, PricingRule] = {
    SpotType.GENERAL: DailyCapPricing(),
    SpotType.DISABLED: DailyCapPricing(),
    SpotType.ELECTRIC_VEHICLES: DailyCapPricing(),
    SpotType.MANAGEMENT: FreePricingRule(),
    SpotType.WORKERS: FreePricingRule(),
    SpotType.VISITORS: FreePricingRule(),
}


def rule_for(spot_type: SpotType) -> PricingRule:
    return DEFAULT_PRICING_RULES[spot_type]
