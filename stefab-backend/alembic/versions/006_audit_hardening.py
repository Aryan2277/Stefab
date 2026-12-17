"""Audit hardening: outcome/request id/before-after fields and append-only guards.

Revision ID: 006_audit_hardening
Revises: 005_stock_movements
Create Date: 2026-11-14
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "006_audit_hardening"
down_revision: Union[str, None] = "005_stock_movements"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


APPEND_ONLY_TABLES = ("audit_logs", "stock_movements")

# Company-wide audit rows (ADMIN login, branch administration) carry no branch and
# only became representable in this revision. The pre-006 schema made branch_id
# NOT NULL, so a downgrade must move those rows somewhere rather than delete them:
# they are parked in this table on the way down and moved back on the way up.
BRANCHLESS_ARCHIVE = "audit_logs_company_wide_archive"


def upgrade() -> None:
    # Company-wide events (ADMIN login, branch administration) have no single
    # branch, so the audit trail must allow a NULL branch_id. Existing scoped
    # rows keep their branch; nothing is rewritten.
    op.alter_column("audit_logs", "branch_id", existing_type=sa.Integer(), nullable=True)

    op.add_column(
        "audit_logs",
        sa.Column("result", sa.String(length=20), nullable=False, server_default="success"),
    )
    op.add_column("audit_logs", sa.Column("request_id", sa.String(length=64), nullable=True))
    op.add_column("audit_logs", sa.Column("previous_value", sa.Text(), nullable=True))
    op.add_column("audit_logs", sa.Column("new_value", sa.Text(), nullable=True))

    op.create_index("ix_audit_logs_result", "audit_logs", ["result"])
    op.create_index("ix_audit_logs_request_id", "audit_logs", ["request_id"])
    op.create_index(
        "ix_audit_logs_branch_timestamp", "audit_logs", ["branch_id", "timestamp"]
    )
    op.create_index("ix_audit_logs_action_timestamp", "audit_logs", ["action", "timestamp"])

    # Append-only enforcement at the database level. Triggers protect the audit
    # trail (and the stock ledger) even for the application's own database role,
    # which owns these tables and could otherwise UPDATE/DELETE them.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_append_only_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only; % is not permitted', TG_TABLE_NAME, TG_OP
                USING ERRCODE = 'restrict_violation';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    for table in APPEND_ONLY_TABLES:
        op.execute(
            f"""
            CREATE TRIGGER trg_{table}_append_only
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION reject_append_only_mutation();
            """
        )

    # Restore any company-wide rows parked by an earlier downgrade. This runs before
    # the guards are re-armed, and branch_id is already nullable again here, so the
    # rows go back exactly as they were.
    op.execute(
        f"""
        DO $$
        DECLARE
            restored bigint;
        BEGIN
            IF to_regclass('public.{BRANCHLESS_ARCHIVE}') IS NOT NULL THEN
                INSERT INTO audit_logs SELECT * FROM {BRANCHLESS_ARCHIVE};
                GET DIAGNOSTICS restored = ROW_COUNT;
                DROP TABLE {BRANCHLESS_ARCHIVE};
                RAISE NOTICE '006 upgrade: restored % company-wide audit row(s) from %',
                    restored, '{BRANCHLESS_ARCHIVE}';
            END IF;
        END;
        $$;
        """
    )

    # Keep DELETE/UPDATE privileges off the table for non-owner roles as a second
    # layer; the trigger above is what protects owner connections such as Neon's.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'stefab_app') THEN
                EXECUTE 'REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs, stock_movements FROM stefab_app';
            END IF;
        END;
        $$;
        """
    )


def downgrade() -> None:
    # Drop the guards first: without this the archive step below cannot delete the
    # company-wide rows, and the final SET NOT NULL could never succeed.
    for table in APPEND_ONLY_TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_append_only ON {table}")
    op.execute("DROP FUNCTION IF EXISTS reject_append_only_mutation()")

    # Park company-wide rows (branch_id IS NULL) instead of letting the downgrade
    # fail or silently dropping the audit trail. `upgrade()` moves them back.
    op.execute(
        f"""
        DO $$
        DECLARE
            parked bigint;
        BEGIN
            SELECT count(*) INTO parked FROM audit_logs WHERE branch_id IS NULL;
            IF parked > 0 THEN
                CREATE TABLE IF NOT EXISTS {BRANCHLESS_ARCHIVE}
                    (LIKE audit_logs INCLUDING DEFAULTS);
                INSERT INTO {BRANCHLESS_ARCHIVE} SELECT * FROM audit_logs WHERE branch_id IS NULL;
                DELETE FROM audit_logs WHERE branch_id IS NULL;
                RAISE NOTICE '006 downgrade: parked % company-wide audit row(s) in %',
                    parked, '{BRANCHLESS_ARCHIVE}';
            END IF;
        END;
        $$;
        """
    )

    op.drop_index("ix_audit_logs_action_timestamp", table_name="audit_logs")
    op.drop_index("ix_audit_logs_branch_timestamp", table_name="audit_logs")
    op.drop_index("ix_audit_logs_request_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_result", table_name="audit_logs")
    op.drop_column("audit_logs", "new_value")
    op.drop_column("audit_logs", "previous_value")
    op.drop_column("audit_logs", "request_id")
    op.drop_column("audit_logs", "result")
    # Safe now: company-wide rows were parked above, so every remaining row has a
    # branch and the pre-006 NOT NULL invariant can be restored.
    op.alter_column("audit_logs", "branch_id", existing_type=sa.Integer(), nullable=False)
