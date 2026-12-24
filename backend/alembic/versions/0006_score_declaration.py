"""What the engine declares of a table of scores: that its labels are names it shows, and the rule its events
follow (`run_scores.declared`). Null for every table there is: no engine said it yet, and events are only
made from a table that has it.

The new check reads the table once under a lock; it holds a row for each recording with sound events.

Downgrade: the column goes. The older application does not know it.

Revision ID: 0006_score_declaration
Revises: 0005_engine_runs
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006_score_declaration"
down_revision = "0005_engine_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "run_scores",
        sa.Column("declared", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_check_constraint(
        op.f("ck_run_scores_declared"), "run_scores", "jsonb_typeof(declared) = 'object'"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_run_scores_declared"), "run_scores", type_="check")
    op.drop_column("run_scores", "declared")
