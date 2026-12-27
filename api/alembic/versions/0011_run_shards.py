"""run shards: one nuclei batch becomes several runs, each with a slice of the templates (S1)

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("plugin_runs", sa.Column("shard", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("plugin_runs", "shard")
