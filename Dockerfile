# Build with an immutable digest-pinned Python base image:
# docker build --build-arg PYTHON_BASE_IMAGE='python:3.12-slim@sha256:<verified-digest>' -t wameed:<version> .
ARG PYTHON_BASE_IMAGE
FROM ${PYTHON_BASE_IMAGE}

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    WAMEED_BIND_HOST=0.0.0.0 \
    WAMEED_PORT=8000 \
    WAMEED_STORAGE_DIR=/var/lib/wameed \
    WAMEED_CONFIG_ROOT=/app/configs/imaging \
    WAMEED_DASHBOARD_DIR=/app/web/dashboard

WORKDIR /app

# The lock must be generated, reviewed and committed before a production build.
# It must hash-pin every runtime and build dependency, including setuptools.
COPY requirements/production.lock /tmp/production.lock
RUN python -m pip install --no-cache-dir --require-hashes -r /tmp/production.lock

COPY pyproject.toml README.md ./
COPY src ./src
COPY scripts/serve_application.py ./scripts/serve_application.py
COPY configs/imaging ./configs/imaging
COPY web/dashboard ./web/dashboard

# Install the project without resolving or downloading any additional dependencies.
RUN python -m pip install --no-cache-dir --no-deps --no-build-isolation . \
    && groupadd --gid 10001 wameed \
    && useradd --uid 10001 --gid 10001 --home-dir /nonexistent \
       --shell /usr/sbin/nologin --no-create-home wameed \
    && mkdir -p /var/lib/wameed \
    && chown -R 10001:10001 /var/lib/wameed

USER 10001:10001

EXPOSE 8000
VOLUME ["/var/lib/wameed"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

ENTRYPOINT ["python", "scripts/serve_application.py"]
