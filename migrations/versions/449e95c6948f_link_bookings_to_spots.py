"""link_bookings_to_spots

Revision ID: 449e95c6948f
Revises: 8b73e5293017
Create Date: 2026-11-28 14:02:13.743655

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "449e95c6948f"
down_revision: str | Sequence[str] | None = "8b73e5293017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE bookings
            DROP COLUMN lot,
            DROP COLUMN spot,
            ADD COLUMN spot_id UUID NOT NULL REFERENCES spots (id)
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE bookings
            DROP COLUMN spot_id,
            ADD COLUMN lot INTEGER NOT NULL,
            ADD COLUMN spot INTEGER NOT NULL
        """
    )
