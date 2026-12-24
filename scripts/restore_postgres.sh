#!/usr/bin/env bash
set -euo pipefail

# Restauracao de backup PostgreSQL (.dump)
# Uso: ./scripts/restore_postgres.sh backups/osce_db_20261224_020000.dump

if [ $# -lt 1 ]; then
  echo "Uso: $0 <caminho_do_arquivo.dump>"
  exit 1
fi

BACKUP_FILE="$1"
if [ ! -f "$BACKUP_FILE" ]; then
  echo "Arquivo nao encontrado: $BACKUP_FILE"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

set -a
source "${PROJECT_DIR}/.env"
set +a

cat "$BACKUP_FILE" | docker exec -i osce-postgres-prod pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists
echo "Restauracao concluida com sucesso a partir de: $BACKUP_FILE"
