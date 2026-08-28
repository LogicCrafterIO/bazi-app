# BaZi web app — Render/Docker build
# sxtwl is a C extension compiled at install time, so build tools are required.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Build dependencies for sxtwl
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc build-essential libc6-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY bazi_app ./bazi_app

ENV PORT=10000
EXPOSE 10000

CMD ["gunicorn", "bazi_app.app:app", "--bind", "0.0.0.0:10000", \
     "--workers", "1", "--threads", "4", "--timeout", "180", \
     "--graceful-timeout", "30"]
