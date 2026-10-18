# API and worker image. Build context: the repository root (the uv lockfile lives there).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

# DejaVu Sans: the PDF export prints Bulgarian (Cyrillic) text.
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependencies first, so code changes don't reinstall them.
COPY pyproject.toml uv.lock .python-version ./
COPY backend/pyproject.toml backend/pyproject.toml
RUN uv sync --frozen --no-dev --package docuai --no-install-workspace

COPY backend/ backend/
RUN uv sync --frozen --no-dev --package docuai --no-editable

ENV PATH="/app/.venv/bin:$PATH"
WORKDIR /app/backend

RUN useradd --system --uid 10001 docuai && mkdir -p /data && chown docuai /data
USER docuai

EXPOSE 8000
CMD ["uvicorn", "docuai.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
