import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, SQLModel, create_engine, select

from llmux import admin, backends, bench, ollama, openai_api
from llmux.config import Settings
from llmux.errors import error_response, install_error_handlers
from llmux.ratelimit import RateLimiter

logger = logging.getLogger(__name__)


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


app = FastAPI(title="llmux", version="0.1.0", lifespan=lifespan)
install_error_handlers(app)
app.include_router(admin.router)
app.include_router(backends.router)
app.include_router(bench.router)
app.include_router(openai_api.router)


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
