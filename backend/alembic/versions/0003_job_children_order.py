"""Jobs: the children index also holds the id, so a batch's next children in creation order are read
from the index (ORDER BY id LIMIT n) instead of the planner walking the primary key.

`jobs` is live when this runs (at API start), so the new index is built under a new name with
CREATE INDEX CONCURRENTLY before the old one is dropped with DROP INDEX CONCURRENTLY: neither blocks
writes to `jobs`, and the children reads have an index throughout. CONCURRENTLY cannot run in a
transaction block, so both run in `autocommit_block()` (Alembic "Runtime Objects",
MigrationContext.autocommit_block; PostgreSQL "CREATE INDEX", Building Indexes Concurrently). A
build that fails leaves an INVALID index; PostgreSQL's recovery is to drop it and build again,
which a re-run does (IF NOT EXISTS alone would keep the invalid one).

Revision ID: 0003_job_children_order
Revises: 0002_understanding
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_job_children_order"
down_revision = "0002_understanding"
branch_labels = None
depends_on = None

OLD, OLD_COLUMNS = "ix_jobs_parent_job_id", ["parent_job_id"]
NEW, NEW_COLUMNS = "ix_jobs_parent_job_id_id", ["parent_job_id", "id"]


def _swap(build: str, columns: list[str], drop: str) -> None:
    with op.get_context().autocommit_block():
        if _invalid(build):
            op.drop_index(op.f(build), table_name="jobs", postgresql_concurrently=True)
        # IF [NOT] EXISTS: a run stopped between the two statements is safe to run again.
        op.create_index(
            op.f(build), "jobs", columns, postgresql_concurrently=True, if_not_exists=True
        )
        op.drop_index(op.f(drop), table_name="jobs", postgresql_concurrently=True, if_exists=True)


def _invalid(name: str) -> bool:
    """An index of this name left INVALID by a failed concurrent build (offline: never)."""
    if op.get_context().as_sql:
        return False
    found = op.get_bind().execute(
        sa.text(
            "SELECT 1 FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
            "WHERE c.relname = :name AND NOT i.indisvalid"
        ),
        {"name": name},
    )
    return found.scalar() is not None


def upgrade() -> None:
    _swap(NEW, NEW_COLUMNS, OLD)


def downgrade() -> None:
    _swap(OLD, OLD_COLUMNS, NEW)
