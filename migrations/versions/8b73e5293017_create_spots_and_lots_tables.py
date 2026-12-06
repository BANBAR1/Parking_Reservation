"""create_spots_and_lots_tables

Revision ID: 8b73e5293017
Revises: b08caec5a625
Create Date: 2026-11-28 13:50:16.497316

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8b73e5293017"
down_revision: str | Sequence[str] | None = "b08caec5a625"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE lots (
            id UUID PRIMARY KEY,
            number INTEGER UNIQUE NOT NULL,
            status TEXT NOT NULL,
            type TEXT NOT NULL,
            location_type TEXT NOT NULL,
            address TEXT NOT NULL,
            timezone TEXT NOT NULL,
            location_name TEXT
        );

        CREATE TABLE spots (
            id UUID PRIMARY KEY,
            lot_id UUID NOT NULL REFERENCES lots (id),
            number INTEGER NOT NULL,
            status TEXT NOT NULL,
            type TEXT NOT NULL,
            floor INTEGER,
            UNIQUE (lot_id, number)
        )
        """
    )


def downgrade() -> None:
    op.execute("""DROP TABLE spots, lots""")
