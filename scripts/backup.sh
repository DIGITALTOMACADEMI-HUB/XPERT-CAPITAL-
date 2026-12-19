#!/bin/sh
# Sauvegarde PostgreSQL :  DATABASE_URL=postgresql://... sh scripts/backup.sh
set -e
mkdir -p backups
pg_dump "$DATABASE_URL" | gzip > "backups/xpert-$(date +%Y%m%d-%H%M).sql.gz"
echo "Sauvegarde créée dans backups/"
