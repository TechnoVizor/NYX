"""coverage: plugin runs keep their stderr and what they could not check; Balanced keeps info findings (M1, M3/M4)

Revision ID: 0009
Revises: 0008
"""

import json

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

NUCLEI = "projectdiscovery.nuclei"
BALANCED_BEFORE = ["low", "medium", "high", "critical"]
BALANCED_AFTER = ["info", *BALANCED_BEFORE]  # versions and missing headers are info: kept, shown apart from vulns


def _balanced_nuclei_severity(severity: list[str]) -> None:
    op.get_bind().execute(
        sa.text(
            "update scan_profiles set plugin_config = jsonb_set(plugin_config, :path, cast(:sev as jsonb)), "
            "updated_at = now() where name = 'Balanced' and builtin and plugin_config ? :plugin"
        ),
        {"path": [NUCLEI, "severity"], "sev": json.dumps(severity), "plugin": NUCLEI},
    )


def upgrade() -> None:
    op.add_column("plugin_runs", sa.Column("stderr", sa.Text(), nullable=True))
    op.add_column(
        "plugin_runs",
        sa.Column("warnings", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
    )
    _balanced_nuclei_severity(BALANCED_AFTER)


def downgrade() -> None:
    _balanced_nuclei_severity(BALANCED_BEFORE)
    op.drop_column("plugin_runs", "warnings")
    op.drop_column("plugin_runs", "stderr")
