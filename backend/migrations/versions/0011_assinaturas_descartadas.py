"""assinaturas descartadas

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-19 10:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Estabelecimentos que o usuário marcou como "não é assinatura"."""
    op.create_table(
        "recurring_dismissals",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("merchant_key", sa.String(length=120), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "merchant_key", name="uq_recurring_dismissals_user_key"),
    )
    with op.batch_alter_table("recurring_dismissals", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_recurring_dismissals_user_id"), ["user_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("recurring_dismissals", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_recurring_dismissals_user_id"))
    op.drop_table("recurring_dismissals")
