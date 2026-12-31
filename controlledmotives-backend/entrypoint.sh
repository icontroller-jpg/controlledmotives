
#!/bin/sh
set -eu

echo "========================================"
echo "CONTROLLED MOTIVES CONTAINER STARTUP"
echo "========================================"

# Never allow production to accidentally use SQLite.
if [ "${DJANGO_ENV:-}" != "production" ]; then
    echo "ERROR: DJANGO_ENV must be production."
    exit 1
fi

if [ -z "${DATABASE_URL:-}" ]; then
    echo "ERROR: DATABASE_URL is missing."
    exit 1
fi

if [ -z "${SECRET_KEY:-}" ]; then
    echo "ERROR: SECRET_KEY is missing."
    exit 1
fi

echo "Environment: production"
echo "Database: PostgreSQL"
echo "Applying Django migrations..."

python manage.py migrate --noinput

echo "MIGRATIONS COMPLETED SUCCESSFULLY"

echo "Starting Gunicorn..."

exec gunicorn controlledmotives.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers 1 \
    --threads 2 \
    --timeout 120
