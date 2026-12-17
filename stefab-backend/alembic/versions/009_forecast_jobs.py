"""Introduce forecast_jobs as the job interface and add config_hash/dedupe.

Keeps ``forecast_runs`` as the FK-compatible execution table and mirrors rows
into ``forecast_jobs`` so the required interface table exists without rewriting
forecast logic or moving the ``forecast_results.run_id`` foreign key.

Revision ID: 009_forecast_jobs
Revises: 008_fk_indexes
Create Date: 2026-11-14
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "009_forecast_jobs"
down_revision: Union[str, None] = "008_fk_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _create_jobs_table() -> None:
    op.create_table(
        "forecast_jobs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="queued", nullable=False),
        sa.Column("trigger_source", sa.String(length=30), server_default="manual", nullable=False),
        sa.Column("data_version", sa.BigInteger(), nullable=True),
        sa.Column("config_hash", sa.String(length=64), nullable=True),
        sa.Column("machines_total", sa.Integer(), server_default="0", nullable=False),
        sa.Column("machines_completed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("machines_failed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_details", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("requested_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_forecast_jobs_id", "forecast_jobs", ["id"], unique=False)
    op.create_index("ix_forecast_jobs_task_id", "forecast_jobs", ["task_id"], unique=True)
    op.create_index("ix_forecast_jobs_status", "forecast_jobs", ["status"], unique=False)
    op.create_index("ix_forecast_jobs_requested_by_user_id", "forecast_jobs", ["requested_by_user_id"], unique=False)
    op.create_index("ix_forecast_jobs_data_version", "forecast_jobs", ["data_version"], unique=False)
    op.create_index("ix_forecast_jobs_config_hash", "forecast_jobs", ["config_hash"], unique=False)
    op.create_index(
        "uq_forecast_jobs_dedupe",
        "forecast_jobs",
        ["data_version", "config_hash"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running', 'success')"),
    )


def upgrade() -> None:
    op.add_column("forecast_runs", sa.Column("config_hash", sa.String(length=64), nullable=True))
    op.create_index("ix_forecast_runs_config_hash", "forecast_runs", ["config_hash"], unique=False)
    op.create_index(
        "uq_forecast_runs_dedupe",
        "forecast_runs",
        ["data_version", "config_hash"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running', 'success')"),
    )

    _create_jobs_table()

    # Backfill: mark existing runs with the legacy config hash so they remain
    # visible and can participate in dedupe checks where applicable.
    op.execute("UPDATE forecast_runs SET config_hash = 'legacy' WHERE config_hash IS NULL")
    op.execute(
        """
        INSERT INTO forecast_jobs (
            id, task_id, status, trigger_source, data_version, config_hash,
            machines_total, machines_completed, machines_failed, error_details,
            started_at, finished_at, requested_by_user_id, created_at, updated_at
        )
        SELECT
            id, task_id, status, trigger_source, data_version, config_hash,
            machines_total, machines_completed, machines_failed, error_details,
            started_at, finished_at, requested_by_user_id, created_at, updated_at
        FROM forecast_runs
        """
    )
    # Keep the sequence ahead of copied ids so new inserts succeed.
    op.execute(
        "SELECT setval(pg_get_serial_sequence('forecast_jobs', 'id'), "
        "COALESCE((SELECT MAX(id) FROM forecast_jobs), 1), true)"
    )


def downgrade() -> None:
    op.drop_index("uq_forecast_jobs_dedupe", table_name="forecast_jobs")
    op.drop_index("ix_forecast_jobs_config_hash", table_name="forecast_jobs")
    op.drop_index("ix_forecast_jobs_data_version", table_name="forecast_jobs")
    op.drop_index("ix_forecast_jobs_requested_by_user_id", table_name="forecast_jobs")
    op.drop_index("ix_forecast_jobs_status", table_name="forecast_jobs")
    op.drop_index("ix_forecast_jobs_task_id", table_name="forecast_jobs")
    op.drop_index("ix_forecast_jobs_id", table_name="forecast_jobs")
    op.drop_table("forecast_jobs")

    op.drop_index("uq_forecast_runs_dedupe", table_name="forecast_runs")
    op.drop_index("ix_forecast_runs_config_hash", table_name="forecast_runs")
    op.drop_column("forecast_runs", "config_hash")
