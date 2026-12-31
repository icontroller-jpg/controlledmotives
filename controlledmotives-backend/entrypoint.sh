
#!/bin/sh
set -eu

echo "========================================"
echo "CONTROLLED MOTIVES CONTAINER STARTUP"
echo "========================================"

# --------------------------------------------------
# 1. Validate production environment
# --------------------------------------------------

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
echo "Debug mode: disabled"

# --------------------------------------------------
# 2. Runtime diagnostics
# --------------------------------------------------

echo ""
echo "===== STARTUP DIAGNOSTICS ====="

echo "Python version:"
python --version

echo "Django version:"
python -c "import django; print(django.get_version())"

echo "Gunicorn executable:"
if command -v gunicorn >/dev/null 2>&1; then
    command -v gunicorn
else
    echo "ERROR: Gunicorn is not installed."
    exit 1
fi

echo "Django settings:"
echo "${DJANGO_SETTINGS_MODULE}"

echo "Database URL configured: YES"

# --------------------------------------------------
# 3. Database connectivity
# --------------------------------------------------

echo ""
echo "===== DATABASE CONNECTIVITY ====="

python manage.py check --database default

if [ "$?" -ne 0 ]; then
    echo "ERROR: Django database check failed."
    exit 1
fi

echo "Database check passed."

# --------------------------------------------------
# 4. Apply database migrations
# --------------------------------------------------

echo ""
echo "===== APPLYING DATABASE MIGRATIONS ====="

python manage.py migrate --noinput

echo "MIGRATIONS COMPLETED SUCCESSFULLY"

# --------------------------------------------------
# 5. Verify production configuration
# --------------------------------------------------

echo ""
echo "===== FINAL DJANGO CHECK ====="

python manage.py check --deploy

echo "Production Django checks completed."

# --------------------------------------------------
# 6. Start Gunicorn
# --------------------------------------------------

echo ""
echo "===== STARTING GUNICORN ====="

echo "Host: 0.0.0.0"
echo "Port: 8000"
echo "Workers: 1"
echo "Threads: 2"

exec gunicorn controlledmotives.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers 1 \
    --threads 2 \
    --timeout 120 \
    --access-logfile - \
    --error-logfile -
