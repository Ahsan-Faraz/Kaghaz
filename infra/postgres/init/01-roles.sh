#!/usr/bin/env bash
# Runs once on first DB start (empty volume). The SQL lives in /sql/roles.sql.
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v owner_pw="$KAGHAZ_OWNER_DB_PASSWORD" \
  -v app_pw="$KAGHAZ_APP_DB_PASSWORD" \
  -v ingest_pw="$KAGHAZ_INGEST_DB_PASSWORD" \
  -f /kaghaz-sql/roles.sql
