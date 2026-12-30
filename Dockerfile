# syntax=docker/dockerfile:1

# Stage 1: Builder (heremetic wheel install into /install)
FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

COPY pyproject.toml ./
COPY src/ ./src/

RUN pip install --no-cache-dir --prefix=/install . \
    && find /install -type d -name "__pycache__" -exec rm -rf {} + \
    && find /install -type f -name "*.pyc" -delete

# Stage 2: CIS Non-Root Minimal Runtime (UID/GID 10001)
FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    HOME=/tmp

RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/data /app/audit_logs \
    && chown -R 10001:10001 /app

WORKDIR /app

COPY --from=builder /install /usr/local
COPY --chown=10001:10001 config/ ./config/
COPY --chown=10001:10001 policies/ ./policies/
COPY --chown=10001:10001 prompts/ ./prompts/
COPY --chown=10001:10001 skills/ ./skills/

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3)"]

USER 10001:10001

ENTRYPOINT ["sh", "-c", "ad-guard-pilot check-env && exec uvicorn ad_guard_pilot.mcp.server_sse:create_default_app --factory --host 0.0.0.0 --port ${PORT:-8080}"]
