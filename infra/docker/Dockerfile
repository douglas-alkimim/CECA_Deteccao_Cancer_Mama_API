FROM ghcr.io/astral-sh/uv:0.9.17 AS uv
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /uvx /bin/
COPY pyproject.toml uv.lock .python-version README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    UV_HTTP_TIMEOUT=600 uv sync --frozen --no-install-project

COPY src/ src/
COPY scripts/ scripts/
COPY test/ test/
COPY infra/ infra/
COPY docs/modelos-em-producao.md docs/modelos-em-producao.md
COPY artifacts/models/breakhis-three-model-v3-20261129/ artifacts/models/breakhis-three-model-v3-20261129/

RUN .venv/bin/python scripts/verify_model_release.py

ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

EXPOSE 8000
