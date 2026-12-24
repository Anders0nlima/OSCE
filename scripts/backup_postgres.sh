#!/usr/bin/env bash
set -euo pipefail

# Backup diario automatizado do PostgreSQL (OSCE FAMED-UFPA)
# Uso sugerido no cron (todos os dias as 02:00):
# 0 2 * * * /opt/osce/scripts/backup_postgres.sh >> /var/log/osce_backup.log 2>&1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
BACKUP_DIR="${PROJECT_DIR}/backups"
RETENTION_DAYS=14

mkdir -p "$BACKUP_DIR"

# Carrega variaveis do .env
set -a
source "${PROJECT_DIR}/.env"
set +a

TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_FILE="${BACKUP_DIR}/osce_db_${TIMESTAMP}.dump"

docker exec osce-postgres-prod pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "$BACKUP_FILE"

echo "[$(date -Iseconds)] Backup concluido: ${BACKUP_FILE} ($(du -h "$BACKUP_FILE" | cut -f1))"

# Remove backups mais antigos que RETENTION_DAYS dias
find "$BACKUP_DIR" -name "osce_db_*.dump" -type f -mtime +${RETENTION_DAYS} -delete
