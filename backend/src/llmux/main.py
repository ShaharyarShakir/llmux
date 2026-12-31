import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, SQLModel, create_engine, select

from llmux import (
    admin,
    backends,
    bench,
    metrics,
    ollama,
    openai_api,
    playground,
)
from llmux.config import Settings
from llmux.errors import error_response, install_error_handlers
from llmux.ratelimit import RateLimiter

logger = logging.getLogger(__name__)

# Made by `pnpm build`.
WEB_DIST = Path(__file__).parents[3] / "web" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()  # raises, and so stops startup, if the admin token is unset
    engine = create_engine(settings.database_url)
    SQLModel.metadata.create_all(engine)
    app.state.settings = settings
    app.state.engine = engine
    app.state.rate_limiter = RateLimiter(settings.rate_limit_per_minute)
    app.state.failed_backends = set()
    app.state.on_gpu = False
    app.state.bench_running = False
    async with ollama.create_client(settings.ollama_url) as app.state.ollama:
        yield
    engine.dispose()


def mount_ui(app: FastAPI, directory: Path) -> None:
    """Serve the admin UI at /ui/ if it has been built. The API works without it."""
    if directory.is_dir():
        app.mount("/ui", StaticFiles(directory=directory, html=True), name="ui")


app = FastAPI(title="llmux", version="0.1.0", lifespan=lifespan)
install_error_handlers(app)
app.add_middleware(metrics.RequestMetrics)
app.include_router(admin.router)
app.include_router(backends.router)
app.include_router(bench.router)
app.include_router(metrics.router)
app.include_router(openai_api.router)
app.include_router(playground.router)
mount_ui(app, WEB_DIST)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """The process is up."""
    return {"status": "ok"}


@app.get("/readyz", response_model=None)
def readyz(request: Request) -> dict[str, str] | JSONResponse:
    """The process can serve requests: its database answers."""
    try:
        with Session(request.app.state.engine) as session:
            session.exec(select(1)).one()
    except SQLAlchemyError:
        logger.exception("Readiness check failed")
        return error_response(503, "Database unavailable")
    return {"status": "ready"}
