# InsightPilot API. Build from the repository root:  docker build -t insightpilot-api .
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MPLCONFIGDIR=/app/.matplotlib \
    ENVIRONMENT=production \
    MALLOC_ARENA_MAX=2 \
    STORAGE_DIR=/data/sessions

WORKDIR /app/backend

COPY backend/requirements.txt .
RUN pip install -r requirements.txt \
    # Build matplotlib's font cache now, not on the first report after every cold start.
    && python -c "import matplotlib.pyplot"

COPY backend/app ./app
COPY samples /app/samples

# Run as a normal user; uploads live in /data/sessions and are deleted after 24 hours.
RUN useradd --create-home insightpilot \
    && mkdir -p /data/sessions \
    && chown -R insightpilot /data /app/.matplotlib
USER insightpilot

EXPOSE 8000
# Hosts like Render set PORT; locally it falls back to 8000.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
