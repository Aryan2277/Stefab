from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool

from app.config import settings
from app.database import Base, build_database_url, create_database_engine
import app.models  # noqa: F401 - ensure all models are registered

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Migrations run as the database OWNER, never the runtime application role.
# MIGRATION_DATABASE_URL takes precedence; DATABASE_URL is the demo fallback.
_migration_url = build_database_url(
    settings.MIGRATION_DATABASE_URL or settings.DATABASE_URL
)
config.set_main_option(
    "sqlalchemy.url",
    _migration_url.render_as_string(hide_password=False).replace("%", "%%"),
)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emit SQL only)."""
    context.configure(
        url=_migration_url.render_as_string(hide_password=False),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using the owner role."""
    connectable = create_database_engine(_migration_url, pool=False)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
