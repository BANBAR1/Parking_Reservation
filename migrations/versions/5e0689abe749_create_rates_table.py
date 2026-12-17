"""create_rates_table

Revision ID: 5e0689abe749
Revises: 449e95c6948f
Create Date: 2026-12-12 20:00:17.774996

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5e0689abe749"
down_revision: str | Sequence[str] | None = "449e95c6948f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE rates (
    spot_type TEXT NOT NULL PRIMARY KEY,
    hourly_rate NUMERIC(10, 2) NOT NULL CHECK (hourly_rate >= 0)
    );
    INSERT INTO rates (spot_type, hourly_rate) VALUES
        ('GENERAL', 2.50),
        ('DISABLED', 1.00),
        ('ELECTRIC_VEHICLES', 3.50),
        ('MANAGEMENT', 0.00),
        ('WORKERS', 0.00),
        ('VISITORS', 0.00);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE rates")
