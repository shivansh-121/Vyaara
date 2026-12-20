#!/usr/bin/env sh
set -eu

if [ "$#" -lt 1 ]; then
  echo "Usage: $0 <backup_file.sql.gz>" >&2
  exit 1
fi

BACKUP_FILE="$1"
SHA_FILE="${BACKUP_FILE}.sha256"

if [ -f "$SHA_FILE" ]; then
  sha256sum -c "$SHA_FILE"
fi

PGHOST="${POSTGRES_HOST:-postgres}"
PGPORT="${POSTGRES_PORT:-5432}"
PGUSER="${POSTGRES_USER:-vyaara}"
PGDATABASE="${POSTGRES_DB:-vyaara_erp}"

pg_restore -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" --clean --if-exists "$BACKUP_FILE"
echo "Database restored from: $BACKUP_FILE"
