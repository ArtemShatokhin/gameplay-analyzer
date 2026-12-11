# One recipe for every Python service: PACKAGE picks the workspace package, and so the dependencies, installed.
# Python 3.12 as the workspace requires; uv pinned to the release current when this was written.
FROM python:3.12.16-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv
ARG PACKAGE
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 GA_WORK_DIR=/work
WORKDIR /app
COPY . .
RUN uv sync --frozen --no-dev --package ${PACKAGE} && mkdir -p /work
