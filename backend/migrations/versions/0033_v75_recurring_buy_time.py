"""75-recurring: a buy plan's usual execution time

* ``recurring_plans.buy_time`` (String(5), nullable): "HH:MM" ET typed by the owner.
* ``recurring_plans.learned_buy_time`` (String(5), nullable): learned from confirmed fills.
* ``recurring_plans.learned_fills`` (Integer, nullable): fills the last learning saw.
* ``transactions.estimate_price_time`` (String(5), nullable): the time an est. buy was
  priced at (``NULL`` = the close).
* ``recurring_skips`` (plan_id, due_date, unique): runs the owner marked as not happened.

Idempotent: columns are added only when absent and dropped on downgrade only when present.

Revision ID: a1c5e9b3d7f2
Revises: f4d8b2a6c0e1 (0032, conversion fees in USD)
Create Date: 2026-12-02 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a1c5e9b3d7f2"
down_revision: str | Sequence[str] | None = "f4d8b2a6c0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ADDED: tuple[tuple[str, str, sa.types.TypeEngine], ...] = (  # type: ignore[type-arg]
    ("recurring_plans", "buy_time", sa.String(5)),
    ("recurring_plans", "learned_buy_time", sa.String(5)),
    ("recurring_plans", "learned_fills", sa.Integer()),
    ("transactions", "estimate_price_time", sa.String(5)),
)


_SKIPS = "recurring_skips"


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "recurring_plans" in tables and _SKIPS not in tables:
        op.create_table(
            _SKIPS,
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "plan_id",
                sa.Integer(),
                sa.ForeignKey("recurring_plans.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("due_date", sa.Date(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(),
                server_default=sa.func.current_timestamp(),
                nullable=False,
            ),
            sa.UniqueConstraint("plan_id", "due_date", name="uq_recurring_skips_plan_due"),
        )
        op.create_index("ix_recurring_skips_plan_id", _SKIPS, ["plan_id"])
    for table, name, type_ in _ADDED:
        if table not in tables:
            continue
        if name not in {c["name"] for c in inspector.get_columns(table)}:
            with op.batch_alter_table(table, schema=None) as batch_op:
                batch_op.add_column(sa.Column(name, type_, nullable=True))


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if _SKIPS in tables:
        op.drop_index("ix_recurring_skips_plan_id", table_name=_SKIPS)
        op.drop_table(_SKIPS)
    for table, name, _type in reversed(_ADDED):
        if table not in tables:
            continue
        if name in {c["name"] for c in inspector.get_columns(table)}:
            with op.batch_alter_table(table, schema=None) as batch_op:
                batch_op.drop_column(name)
