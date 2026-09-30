"""FastAPI entry point: `uvicorn app.main:app --reload` from the backend/ directory."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .engine import RunRegistry
from .llm import LLM, default_llm
from .routes import documents, runs
from .storage import RunStore

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def create_app(llm_factory: Callable[[], LLM] = default_llm, store: RunStore | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.registry = RunRegistry(llm_factory, store or RunStore(config.DATA_DIR))
        yield
        await app.state.registry.shutdown()

    app = FastAPI(title="NegotiAItor", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(documents.router)
    app.include_router(runs.router)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
