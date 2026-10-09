FROM python:3.11-slim

RUN apt-get update && apt-get install -y \
    libjpeg-dev zlib1g-dev libpng-dev libpq-dev libfreetype6-dev gcc curl postgresql-client \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=controlledmotives.settings

WORKDIR /app

COPY requirements.txt .
RUN pip install --upgrade pip --no-cache-dir
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN SECRET_KEY=dummy-build-time-key python manage.py collectstatic --noinput

EXPOSE 8000

CMD ["sh", "-c", "python manage.py migrate && (python manage.py seed_demo_stories --reset || true) && gunicorn controlledmotives.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 120"]