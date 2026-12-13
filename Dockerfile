FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=shabdkosh.render_settings SHABDKOSH_PLATFORM=render

RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates ffmpeg \
    && apt-get clean && find /var/lib/apt/lists -mindepth 1 -delete \
    && useradd --create-home app

WORKDIR /app
RUN install -d -o app -g app /app/staticfiles
COPY requirements.txt requirements-hosted.txt requirements-render.txt ./
RUN pip install --no-cache-dir -r requirements-render.txt
COPY --chown=app:app manage.py ./
COPY --chown=app:app lexicon/ lexicon/
COPY --chown=app:app shabdkosh/ shabdkosh/
USER app

CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py collectstatic --noinput && exec gunicorn shabdkosh.wsgi:application --bind 0.0.0.0:${PORT:-10000} --workers 1 --threads 2 --timeout 120"]
