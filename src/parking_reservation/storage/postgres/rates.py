from dataclasses import dataclass, field
from decimal import Decimal

import psycopg

from parking_reservation.errors import RateNotFoundError
from parking_reservation.models import SpotType


@dataclass
class PostgresRateRepository:
    database_url: str
    _connection: psycopg.Connection = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._connection = psycopg.connect(self.database_url, autocommit=True)

    def rate_for(self, spot_type: SpotType) -> Decimal:
        row = self._connection.execute(
            "SELECT hourly_rate FROM rates WHERE spot_type = %s",
            (spot_type.value,),
        ).fetchone()

        if row is None:
            raise RateNotFoundError(f"There is no hourly rate for spot type {spot_type.value}")

        return Decimal(row[0])
