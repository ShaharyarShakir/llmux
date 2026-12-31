# The admin UI, built to static files.
FROM node:24-trixie-slim AS web
WORKDIR /app/web
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
RUN corepack enable
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

# The Python environment. The uv image has the same Python as the final one.
FROM ghcr.io/astral-sh/uv:python3.15-trixie-slim AS python
WORKDIR /app/backend
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
# Dependencies first, so that a code change does not install them again.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/README.md ./
COPY backend/src ./src
RUN uv sync --locked --no-dev

FROM python:3.15-slim-trixie
RUN useradd --system --uid 10001 llmux && install -d -o llmux /data
# The same layout as the repo: the gateway looks for the UI in ../web/dist.
WORKDIR /app/backend
COPY --from=python /app/backend /app/backend
COPY --from=web /app/web/dist /app/web/dist
ENV PATH=/app/backend/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    LLMUX_DATABASE_URL=sqlite:////data/llmux.db
USER llmux
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=4)"]
# One process: the rate limiter and the backend state are in memory.
CMD ["fastapi", "run", "src/llmux/main.py", "--host", "0.0.0.0", "--port", "8000"]
