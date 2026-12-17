"""Production hardening: UTC timestamps, data version counter, forecast runs.

Revision ID: 002_production_hardening
Revises: 001_initial_schema
Create Date: 2026-11-09
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002_production_hardening"
down_revision: Union[str, None] = "001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# All existing timestamp columns become TIMESTAMP WITH TIME ZONE. Existing
# naive values are interpreted as UTC.
# Migration 001 created both a UNIQUE constraint and a unique index for these
# columns. The models define a unique index only, so the constraint is
# redundant; removing it keeps metadata and schema in sync (alembic check).
REDUNDANT_UNIQUE_CONSTRAINTS = {
    "categories": ("categories_name_key", "name"),
    "components": ("components_name_key", "name"),
    "customer_segments": ("customer_segments_name_key", "name"),
    "machines": ("machines_model_code_key", "model_code"),
    "regions": ("regions_name_key", "name"),
    "users": ("users_email_key", "email"),
}

TIMESTAMP_COLUMNS = {
    "categories": ["created_at", "updated_at"],
    "regions": ["created_at", "updated_at"],
    "customer_segments": ["created_at", "updated_at"],
    "machines": ["created_at", "updated_at"],
    "orders": ["created_at", "updated_at"],
    "inventory_levels": ["created_at", "updated_at"],
    "components": ["created_at", "updated_at"],
    "bom_items": ["created_at", "updated_at"],
    "component_stock": ["created_at", "updated_at"],
    "forecast_results": ["created_at", "updated_at", "generated_at"],
    "users": ["created_at", "updated_at", "last_login"],
    "audit_logs": ["created_at", "updated_at", "timestamp"],
    "error_logs": ["created_at", "updated_at", "timestamp"],
    "data_imports": ["created_at", "updated_at", "imported_at"],
}


def upgrade() -> None:
    # 1. Timestamps -> timezone-aware UTC.
    for table, columns in TIMESTAMP_COLUMNS.items():
        for column in columns:
            op.alter_column(
                table,
                column,
                existing_type=sa.DateTime(),
                type_=sa.DateTime(timezone=True),
                existing_nullable=(column in {"last_login"}),
                postgresql_using=f"{column} AT TIME ZONE 'UTC'",
            )

    # 2. Drop duplicate unique constraints (unique indexes remain).
    for table, (constraint_name, _column) in REDUNDANT_UNIQUE_CONSTRAINTS.items():
        op.drop_constraint(constraint_name, table, type_="unique")

    # 3. Single-row data version counter.
    op.create_table(
        "data_version",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("version", sa.BigInteger(), server_default="1", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1", name="ck_data_version_single_row"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute("INSERT INTO data_version (id, version) VALUES (1, 1) ON CONFLICT (id) DO NOTHING")

    # 4. Forecast run tracking.
    op.create_table(
        "forecast_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="queued", nullable=False),
        sa.Column("trigger_source", sa.String(length=30), server_default="manual", nullable=False),
        sa.Column("data_version", sa.BigInteger(), nullable=True),
        sa.Column("machines_total", sa.Integer(), server_default="0", nullable=False),
        sa.Column("machines_completed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("machines_failed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_details", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("requested_by_user_id", sa.Integer(), nullable=True),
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
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_forecast_runs_id", "forecast_runs", ["id"], unique=False)
    op.create_index("ix_forecast_runs_task_id", "forecast_runs", ["task_id"], unique=True)
    op.create_index("ix_forecast_runs_status", "forecast_runs", ["status"], unique=False)
    op.create_index(
        "ix_forecast_runs_requested_by_user_id",
        "forecast_runs",
        ["requested_by_user_id"],
        unique=False,
    )

    # 5. Link persisted forecasts to input data version and producing run.
    op.add_column(
        "forecast_results",
        sa.Column("data_version", sa.BigInteger(), server_default="0", nullable=False),
    )
    op.add_column("forecast_results", sa.Column("run_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_forecast_results_run_id",
        "forecast_results",
        "forecast_runs",
        ["run_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_forecast_results_run_id", "forecast_results", ["run_id"], unique=False)

    # 6. Indexes that model metadata declares but the initial migration missed.
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"], unique=False)
    op.create_index("ix_data_imports_user_id", "data_imports", ["user_id"], unique=False)
    op.create_index(
        "ix_component_stock_as_of_date", "component_stock", ["as_of_date"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_component_stock_as_of_date", table_name="component_stock")
    op.drop_index("ix_data_imports_user_id", table_name="data_imports")
    op.drop_index("ix_audit_logs_user_id", table_name="audit_logs")

    op.drop_index("ix_forecast_results_run_id", table_name="forecast_results")
    op.drop_constraint("fk_forecast_results_run_id", "forecast_results", type_="foreignkey")
    op.drop_column("forecast_results", "run_id")
    op.drop_column("forecast_results", "data_version")

    op.drop_index("ix_forecast_runs_requested_by_user_id", table_name="forecast_runs")
    op.drop_index("ix_forecast_runs_status", table_name="forecast_runs")
    op.drop_index("ix_forecast_runs_task_id", table_name="forecast_runs")
    op.drop_index("ix_forecast_runs_id", table_name="forecast_runs")
    op.drop_table("forecast_runs")
    op.drop_table("data_version")

    # Recreate the unique constraints exactly as migration 001 defined them.
    for table, (constraint_name, column) in REDUNDANT_UNIQUE_CONSTRAINTS.items():
        op.create_unique_constraint(constraint_name, table, [column])

    for table, columns in TIMESTAMP_COLUMNS.items():
        for column in columns:
            op.alter_column(
                table,
                column,
                existing_type=sa.DateTime(timezone=True),
                type_=sa.DateTime(),
                existing_nullable=(column in {"last_login"}),
                postgresql_using=f"{column} AT TIME ZONE 'UTC'",
            )
