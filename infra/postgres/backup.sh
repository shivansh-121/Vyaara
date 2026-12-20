#!/usr/bin/env sh
set -eu

BACKUP_DIR="${BACKUP_DIR:-/backups}"
TIMESTAMP="$(date -u +"%Y%m%dT%H%M%SZ")"
PGHOST="${POSTGRES_HOST:-postgres}"
PGPORT="${POSTGRES_PORT:-5432}"
PGUSER="${POSTGRES_USER:-vyaara}"
PGDATABASE="${POSTGRES_DB:-vyaara_erp}"

mkdir -p "$BACKUP_DIR"
OUT_FILE="$BACKUP_DIR/vyaara_${PGDATABASE}_${TIMESTAMP}.sql.gz"
SHA_FILE="${OUT_FILE}.sha256"

pg_dump -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" --format=custom --compress=9 > "$OUT_FILE"
sha256sum "$OUT_FILE" > "$SHA_FILE"

echo "Backup created: $OUT_FILE"
echo "Checksum written: $SHA_FILE"
