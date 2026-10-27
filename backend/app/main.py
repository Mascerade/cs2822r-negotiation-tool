"""FastAPI entry point: `uvicorn app.main:app --reload` from the backend/ directory."""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .case_engine import CaseRegistry
from .case_store import CaseStore
from .engine import RunRegistry
from .llm import LLM, default_llm
from .routes import cases, documents, runs
from .storage import RunStore

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def _llm_factory_from_env() -> Callable[[], LLM]:
    if os.environ.get("NEGOTIAITOR_DEMO") == "1":
        from .demo_llm import DemoLLM

        logging.getLogger(__name__).warning("Demo mode: using canned responses, not the Claude API")
        return DemoLLM
    return default_llm


def create_app(
    llm_factory: Callable[[], LLM] | None = None,
    store: RunStore | None = None,
    case_store: CaseStore | None = None,
) -> FastAPI:
    llm_factory = llm_factory or _llm_factory_from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.registry = RunRegistry(llm_factory, store or RunStore(config.DATA_DIR))
        app.state.cases = CaseRegistry(llm_factory, case_store or CaseStore(config.DATA_DIR), app.state.registry)
        yield
        await app.state.cases.shutdown()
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
    app.include_router(cases.router)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
