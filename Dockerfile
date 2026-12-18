# Image for the server at inst.yablonskyy.com (see docs/server.md).
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY config/ config/
COPY posts/ posts/

ARG GIT_SHA=dev
ENV PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    GITHUB_WORKSPACE=/app \
    GIT_SHA=${GIT_SHA} \
    PORT=8000 \
    DATA_DIR=/app/data

RUN useradd --system --uid 10001 igauto && mkdir -p /app/reports /app/data && chown igauto /app/reports /app/data
USER igauto

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4)"

CMD ["python", "-m", "igauto", "serve"]
