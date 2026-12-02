"""75-recurring: dollars a conversion plan keeps in the USD account per run

* ``recurring_plans.expected_kept_usd`` (Numeric(18, 6), nullable): USD each estimated
  conversion keeps in the USD account (not sent on to the broker). ``NULL`` = none.

Idempotent: the column is added only when absent and dropped on downgrade only when present.

Revision ID: b7e2c4f9a1d3
Revises: a1c5e9b3d7f2 (0033, buy time)
Create Date: 2026-12-02 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7e2c4f9a1d3"
down_revision: str | Sequence[str] | None = "a1c5e9b3d7f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "recurring_plans"
_COLUMN = "expected_kept_usd"


def _has_column() -> bool | None:
    inspector = sa.inspect(op.get_bind())
    if _TABLE not in set(inspector.get_table_names()):
        return None
    return _COLUMN in {c["name"] for c in inspector.get_columns(_TABLE)}


def upgrade() -> None:
    if _has_column() is False:
        with op.batch_alter_table(_TABLE, schema=None) as batch_op:
            batch_op.add_column(sa.Column(_COLUMN, sa.Numeric(18, 6), nullable=True))


def downgrade() -> None:
    if _has_column():
        with op.batch_alter_table(_TABLE, schema=None) as batch_op:
            batch_op.drop_column(_COLUMN)
