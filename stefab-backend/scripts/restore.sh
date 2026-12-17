#!/bin/bash
# ==============================================================================
# Stefab Smart Demand & Production Planning System - PostgreSQL Restore Script
# ==============================================================================
# Usage:
#   ./scripts/restore.sh ./backups/stefab_db_backup_20260801_020000.sql
# ==============================================================================

set -e

if [ -z "$1" ]; then
    echo "ERROR: Missing backup file argument."
    echo "Usage: ./scripts/restore.sh <path_to_backup_file.sql>"
    exit 1
fi

BACKUP_FILE="$1"

if [ ! -f "$BACKUP_FILE" ]; then
    echo "ERROR: Backup file does not exist: $BACKUP_FILE"
    exit 1
fi

# Load only simple KEY=VALUE lines (JSON values such as CORS_ORIGINS must
# not be word-split by xargs).
if [ -f .env ]; then
    set -a
    . ./.env
    set +a
fi

echo "=============================================================================="
echo "WARNING: Restoring will overwrite existing data in the Stefab database."
echo "Target File: $BACKUP_FILE"
echo "=============================================================================="
read -p "Type 'RESTORE' to proceed: " CONFIRM

if [ "$CONFIRM" != "RESTORE" ]; then
    echo "Restore aborted by user."
    exit 0
fi

echo "[$(date)] Restoring database from: $BACKUP_FILE ..."
RESTORE_URL="${MIGRATION_DATABASE_URL:-$DATABASE_URL}"
pg_restore --clean --if-exists --no-owner --dbname="$RESTORE_URL" "$BACKUP_FILE"

echo "[$(date)] Database restored successfully!"
