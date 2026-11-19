"""sugestao da ia guardada

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-18 10:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FK = "fk_transactions_suggested_category_id_categories"


def upgrade() -> None:
    """Guarda a primeira sugestão automática de cada transação, para medir o acerto em produção.

    Transações que já existem ficam sem sugestão: a correção apagava o que tinha sido sugerido, e
    preencher só as que não foram corrigidas inflaria o acerto. A medição começa daqui."""
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.add_column(sa.Column("suggested_category_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("suggested_by", sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column("suggested_confidence", sa.Float(), nullable=True))
        batch_op.create_foreign_key(FK, "categories", ["suggested_category_id"], ["id"])


def downgrade() -> None:
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.drop_constraint(FK, type_="foreignkey")
        batch_op.drop_column("suggested_confidence")
        batch_op.drop_column("suggested_by")
        batch_op.drop_column("suggested_category_id")
