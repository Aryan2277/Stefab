"""Stock movement ledger for branch-level inventory changes and transfers.

Append-only ledger: every machine/component stock change gets one row.
Cross-branch transfers are two rows (transfer_out + transfer_in) committed atomically.

Revision ID: 005_stock_movements
Revises: 004_branches_and_scoping
"""

import sqlalchemy as sa
from alembic import op

revision = "005_stock_movements"
down_revision = "004_branches_and_scoping"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stock_movements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("branch_id", sa.Integer(), nullable=False),
        sa.Column("item_type", sa.String(length=20), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("movement_type", sa.String(length=30), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("quantity_before", sa.Integer(), nullable=False),
        sa.Column("quantity_after", sa.Integer(), nullable=False),
        sa.Column("reference_type", sa.String(length=50), nullable=True),
        sa.Column("reference_id", sa.String(length=100), nullable=True),
        sa.Column("related_branch_id", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("performed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("performed_by_email", sa.String(length=255), nullable=True),
        sa.Column("performed_by_name", sa.String(length=150), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.CheckConstraint(
            "quantity_after >= 0", name="ck_stock_movements_after_non_negative"
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["branches.id"], name="fk_stock_movements_branch_id_branches",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["related_branch_id"],
            ["branches.id"],
            name="fk_stock_movements_related_branch_id_branches",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["performed_by_user_id"],
            ["users.id"],
            name="fk_stock_movements_performed_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_stock_movements_id", "stock_movements", ["id"], unique=False)
    op.create_index(
        "ix_stock_movements_branch_id", "stock_movements", ["branch_id"], unique=False
    )
    op.create_index(
        "ix_stock_movements_item_id", "stock_movements", ["item_id"], unique=False
    )
    op.create_index(
        "ix_stock_movements_occurred_at",
        "stock_movements",
        ["occurred_at"],
        unique=False,
    )
    op.create_index(
        "idx_stock_movements_branch_item",
        "stock_movements",
        ["branch_id", "item_type", "item_id", "occurred_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_stock_movements_branch_item", table_name="stock_movements")
    op.drop_index("ix_stock_movements_occurred_at", table_name="stock_movements")
    op.drop_index("ix_stock_movements_item_id", table_name="stock_movements")
    op.drop_index("ix_stock_movements_branch_id", table_name="stock_movements")
    op.drop_index("ix_stock_movements_id", table_name="stock_movements")
    op.drop_table("stock_movements")
