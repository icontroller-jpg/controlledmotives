
FROM python:3.11-slim

RUN apt-get update && apt-get install -y \
    libjpeg-dev zlib1g-dev libpng-dev libpq-dev \
    libfreetype6-dev gcc curl postgresql-client \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=controlledmotives.settings

WORKDIR /app

COPY requirements.txt .

RUN pip install --upgrade pip --no-cache-dir
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

# Normalize Windows line endings and prepare the startup script
RUN sed -i 's/\r$//' /app/entrypoint.sh \
    && chmod 755 /app/entrypoint.sh \
    && test -s /app/entrypoint.sh

RUN BUILDING_IMAGE=True SECRET_KEY=dummy-build-time-key python manage.py collectstatic --noinput

EXPOSE 8000

# Explicitly execute through the shell
ENTRYPOINT ["/bin/sh", "/app/entrypoint.sh"]