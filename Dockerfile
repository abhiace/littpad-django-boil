# syntax=docker/dockerfile:1

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=off \
    PIP_DISABLE_PIP_VERSION_CHECK=on \
    PIP_DEFAULT_TIMEOUT=100

WORKDIR /app

RUN apt-get update \ 
    && apt-get install --no-install-recommends -y build-essential libpq-dev \ 
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./

RUN pip install --upgrade pip \ 
    && pip install -r requirements.txt

COPY web ./web

WORKDIR /app/web

ENV PYTHONPATH=/app/web

EXPOSE 8000

CMD ["gunicorn", "web.wsgi:application", "-c", "gunicorn.conf.py"]
