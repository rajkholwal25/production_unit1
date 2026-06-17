#!/bin/sh
set -e

db_type="$(echo "${DB_TYPE:-}" | tr '[:upper:]' '[:lower:]')"

if [ "$db_type" = "mysql" ]; then
  echo "Checking MySQL ${DB_USER}@${DB_HOST}:${DB_PORT:-3306}/${DB_NAME} ..."
  python scripts/check_db_connection.py || {
    echo ""
    echo "Database connection failed."
    echo "  1. Confirm password in .env on this server (quote special chars): DB_PASSWORD=\"...\""
    echo "  2. On MySQL host ${DB_HOST}, grant access for user ${DB_USER} from Saturn:"
    echo "     CREATE USER IF NOT EXISTS '${DB_USER}'@'192.168.3.4' IDENTIFIED BY 'your-password';"
    echo "     GRANT ALL ON ${DB_NAME}.* TO '${DB_USER}'@'192.168.3.4';"
    echo "     FLUSH PRIVILEGES;"
    echo "  3. Test from Saturn: mysql -h ${DB_HOST} -u ${DB_USER} -p ${DB_NAME}"
    exit 1
  }
fi

if [ "${SKIP_DB_UPGRADE:-0}" != "1" ]; then
  flask db upgrade
  flask ensure-tables
  flask seed-processes
else
  echo "SKIP_DB_UPGRADE=1 — skipping flask db upgrade, ensure-tables, and seed-processes"
fi

exec gunicorn \
  --bind "0.0.0.0:${PORT:-5005}" \
  --workers "${GUNICORN_WORKERS:-2}" \
  --timeout "${GUNICORN_TIMEOUT:-120}" \
  wsgi:app
