FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN addgroup --system app && adduser --system --ingroup app --home /app app

COPY assignment4/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY --chown=app:app assignment4/app /app/app
COPY --chown=app:app assignment4/db /app/db

USER app
EXPOSE 8000 8080

CMD ["python", "-m", "app.run_producer"]

