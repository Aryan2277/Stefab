"""Role-based operations: production decisions and stock requests.

Revision ID: 003_role_based_operations
Revises: 002_production_hardening
Create Date: 2026-11-10
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003_role_based_operations"
down_revision: Union[str, None] = "002_production_hardening"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "production_decisions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("machine_id", sa.Integer(), nullable=False),
        sa.Column("recommended_qty", sa.Integer(), nullable=False),
        sa.Column("decided_qty", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("decided_by_email", sa.String(length=150), nullable=False),
        sa.Column("decided_by_name", sa.String(length=150), nullable=False),
        sa.Column(
            "decided_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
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
            "status IN ('ACCEPTED', 'REJECTED')",
            name="ck_production_decisions_status",
        ),
        sa.ForeignKeyConstraint(["machine_id"], ["machines.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_production_decisions_id", "production_decisions", ["id"], unique=False
    )
    op.create_index(
        "ix_production_decisions_machine_id",
        "production_decisions",
        ["machine_id"],
        unique=False,
    )
    op.create_index(
        "ix_production_decisions_status",
        "production_decisions",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_production_decisions_decided_at",
        "production_decisions",
        ["decided_at"],
        unique=False,
    )

    op.create_table(
        "stock_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("component_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="REQUESTED", nullable=False),
        sa.Column("requested_by_email", sa.String(length=150), nullable=False),
        sa.Column("requested_by_name", sa.String(length=150), nullable=False),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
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
        sa.CheckConstraint("quantity > 0", name="ck_stock_requests_quantity_positive"),
        sa.ForeignKeyConstraint(["component_id"], ["components.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_stock_requests_id", "stock_requests", ["id"], unique=False)
    op.create_index(
        "ix_stock_requests_component_id",
        "stock_requests",
        ["component_id"],
        unique=False,
    )
    op.create_index(
        "ix_stock_requests_status", "stock_requests", ["status"], unique=False
    )
    op.create_index(
        "ix_stock_requests_requested_at",
        "stock_requests",
        ["requested_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_stock_requests_requested_at", table_name="stock_requests")
    op.drop_index("ix_stock_requests_status", table_name="stock_requests")
    op.drop_index("ix_stock_requests_component_id", table_name="stock_requests")
    op.drop_index("ix_stock_requests_id", table_name="stock_requests")
    op.drop_table("stock_requests")

    op.drop_index("ix_production_decisions_decided_at", table_name="production_decisions")
    op.drop_index("ix_production_decisions_status", table_name="production_decisions")
    op.drop_index("ix_production_decisions_machine_id", table_name="production_decisions")
    op.drop_index("ix_production_decisions_id", table_name="production_decisions")
    op.drop_table("production_decisions")
