"""Index the two stock_movements foreign keys that lacked one.

Both columns are ``ON DELETE SET NULL`` targets, so PostgreSQL has to scan the
whole ledger whenever a user or branch is deleted. No query filters on them, so
this is an integrity/maintenance index rather than a measured hot path.

Revision ID: 008_fk_indexes
Revises: 007_login_lockout
Create Date: 2026-11-14
"""

from typing import Sequence, Union

from alembic import op

revision: str = "008_fk_indexes"
down_revision: Union[str, None] = "007_login_lockout"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # CONCURRENTLY keeps the ledger writable on a live database; it cannot run
    # inside a transaction, hence the autocommit block.
    with op.get_context().autocommit_block():
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS "
            "ix_stock_movements_performed_by_user_id "
            "ON stock_movements (performed_by_user_id)"
        )
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS "
            "ix_stock_movements_related_branch_id "
            "ON stock_movements (related_branch_id)"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_stock_movements_related_branch_id")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_stock_movements_performed_by_user_id")
