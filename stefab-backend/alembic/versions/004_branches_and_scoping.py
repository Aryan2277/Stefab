"""Branches and branch scoping fields.

Revision ID: 004_branches_and_scoping
Revises: 003_role_based_operations
Create Date: 2026-11-14
"""

import os
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "004_branches_and_scoping"
down_revision: Union[str, None] = "003_role_based_operations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DEFAULT_CODE = (os.getenv("DEFAULT_BRANCH_CODE") or "DEL").strip().upper() or "DEL"
BRANCH_SEED = [
    {"name": "Mumbai", "location": "Mumbai, Maharashtra", "code": "MUM"},
    {"name": "Delhi", "location": "Delhi NCR", "code": "DEL"},
    {"name": "Pune", "location": "Pune, Maharashtra", "code": "PUN"},
]


def _resolve_default_branch_id(bind) -> int:
    result = bind.execute(
        sa.text("SELECT id FROM branches WHERE code = :code"),
        {"code": DEFAULT_CODE},
    ).scalar()
    if result is None:
        # Fallback: ensure DEL exists and use it.
        result = bind.execute(
            sa.text("SELECT id FROM branches WHERE code = 'DEL'")
        ).scalar()
    if result is None:
        raise RuntimeError(
            f"Cannot backfill branch_id: default branch '{DEFAULT_CODE}' was not seeded."
        )
    return int(result)


def upgrade() -> None:
    op.create_table(
        "branches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("location", sa.String(length=150), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_branches_code"),
    )
    op.create_index("ix_branches_id", "branches", ["id"], unique=False)
    op.create_index("ix_branches_code", "branches", ["code"], unique=True)
    op.create_index("ix_branches_is_active", "branches", ["is_active"], unique=False)

    branches_table = sa.table(
        "branches",
        sa.column("name", sa.String()),
        sa.column("location", sa.String()),
        sa.column("code", sa.String()),
        sa.column("is_active", sa.Boolean()),
    )
    op.bulk_insert(branches_table, BRANCH_SEED)

    bind = op.get_bind()
    default_branch_id = _resolve_default_branch_id(bind)

    # users.branch_id nullable (ADMIN may be company-wide with no branch)
    op.add_column("users", sa.Column("branch_id", sa.Integer(), nullable=True))
    op.create_index("ix_users_branch_id", "users", ["branch_id"], unique=False)
    op.create_foreign_key(
        "fk_users_branch_id_branches",
        "users",
        "branches",
        ["branch_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    # Existing operational users must land in a branch, otherwise every scoped
    # endpoint would 403 for them after the upgrade. ADMIN stays company-wide
    # (branch_id NULL = all branches) and can reassign people afterwards.
    bind.execute(
        sa.text(
            "UPDATE users SET branch_id = :bid "
            "WHERE branch_id IS NULL AND lower(role) <> 'admin'"
        ),
        {"bid": default_branch_id},
    )

    def add_branch_id(table: str, index_name: str) -> None:
        op.add_column(table, sa.Column("branch_id", sa.Integer(), nullable=True))
        op.create_index(index_name, table, ["branch_id"], unique=False)
        op.create_foreign_key(
            f"fk_{table}_branch_id_branches",
            table,
            "branches",
            ["branch_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        # op.execute() takes no parameters, so use the bound connection directly.
        bind.execute(
            sa.text(f"UPDATE {table} SET branch_id = :bid WHERE branch_id IS NULL"),
            {"bid": default_branch_id},
        )
        op.alter_column(table, "branch_id", existing_type=sa.Integer(), nullable=False)

    add_branch_id("orders", "ix_orders_branch_id")
    add_branch_id("inventory_levels", "ix_inventory_levels_branch_id")
    add_branch_id("component_stock", "ix_component_stock_branch_id")
    add_branch_id("production_decisions", "ix_production_decisions_branch_id")
    add_branch_id("stock_requests", "ix_stock_requests_branch_id")
    add_branch_id("data_imports", "ix_data_imports_branch_id")
    add_branch_id("audit_logs", "ix_audit_logs_branch_id")

    op.create_index(
        "idx_orders_branch_date", "orders", ["branch_id", "order_date"], unique=False
    )
    op.create_index(
        "idx_inventory_branch_machine_date",
        "inventory_levels",
        ["branch_id", "machine_id", "as_of_date"],
        unique=False,
    )
    op.create_index(
        "idx_component_stock_branch_date",
        "component_stock",
        ["branch_id", "component_id", "as_of_date"],
        unique=False,
    )


def downgrade() -> None:
    # Company-wide audit rows parked by the 006 downgrade cannot exist below the
    # branch-scoping schema, so the archive table goes with it (it is restored by
    # 006 on the way back up only if the rollback never went below this point).
    op.execute("DROP TABLE IF EXISTS audit_logs_company_wide_archive")

    op.drop_index("idx_component_stock_branch_date", table_name="component_stock")
    op.drop_index("idx_inventory_branch_machine_date", table_name="inventory_levels")
    op.drop_index("idx_orders_branch_date", table_name="orders")

    for table, index_name in [
        ("audit_logs", "ix_audit_logs_branch_id"),
        ("data_imports", "ix_data_imports_branch_id"),
        ("stock_requests", "ix_stock_requests_branch_id"),
        ("production_decisions", "ix_production_decisions_branch_id"),
        ("component_stock", "ix_component_stock_branch_id"),
        ("inventory_levels", "ix_inventory_levels_branch_id"),
        ("orders", "ix_orders_branch_id"),
    ]:
        op.drop_constraint(f"fk_{table}_branch_id_branches", table, type_="foreignkey")
        op.drop_index(index_name, table_name=table)
        op.drop_column(table, "branch_id")

    op.drop_constraint("fk_users_branch_id_branches", "users", type_="foreignkey")
    op.drop_index("ix_users_branch_id", table_name="users")
    op.drop_column("users", "branch_id")

    op.drop_index("ix_branches_is_active", table_name="branches")
    op.drop_index("ix_branches_code", table_name="branches")
    op.drop_index("ix_branches_id", table_name="branches")
    op.drop_table("branches")
