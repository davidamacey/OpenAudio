"""Jobs: the children index also holds the id, so a batch's next children in creation order are read
from the index (ORDER BY id LIMIT n) instead of the planner walking the primary key.

Revision ID: 0003_job_children_order
Revises: 0002_understanding
Create Date: 2026-12-22
"""

from alembic import op

revision = "0003_job_children_order"
down_revision = "0002_understanding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index(op.f("ix_jobs_parent_job_id"), table_name="jobs")
    op.create_index(op.f("ix_jobs_parent_job_id"), "jobs", ["parent_job_id", "id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_jobs_parent_job_id"), table_name="jobs")
    op.create_index(op.f("ix_jobs_parent_job_id"), "jobs", ["parent_job_id"])
