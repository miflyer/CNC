FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# сначала только зависимости: этот слой кешируется и не пересобирается при правке кода
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN python manage.py collectstatic --noinput

# приложение работает не от root: если в нём найдут уязвимость, у взломщика будет меньше прав
RUN useradd --create-home app && chown -R app:app /app
USER app

EXPOSE 8000

# Миграции и посев активов при старте контейнера
CMD sh -c "python manage.py migrate && python manage.py seed_assets && gunicorn config.wsgi:application --bind 0.0.0.0:8000"
