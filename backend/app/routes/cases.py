from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse

from .. import config
from ..case_engine import CaseController, CaseRegistry, CaseStateError
from ..case_schemas import (
    AnswerIn,
    BriefIn,
    BriefMessage,
    Case,
    CaseDocument,
    CaseListItem,
    ExploreSettings,
    QuizAnswer,
    SideIn,
    StrategyIn,
    StrategyTest,
)
from ..case_store import summarize_case
from ..documents import SUPPORTED_EXTENSIONS, UnsupportedDocumentError, clean_filename, extract_document
from ..experiments import estimate_explore_usd, estimate_strategy_usd

router = APIRouter(prefix="/api/cases", tags=["cases"])


def _registry(request: Request) -> CaseRegistry:
    return request.app.state.cases


def _controller(request: Request, case_id: str) -> CaseController:
    controller = _registry(request).controller(case_id)
    if controller is None:
        raise HTTPException(404, "Case not found")
    return controller


def _conflict(exc: CaseStateError) -> HTTPException:
    return HTTPException(409, str(exc))


@router.post("", response_model=Case, status_code=201)
async def create_case(files: list[UploadFile], request: Request) -> Case:
    documents: list[CaseDocument] = []
    skipped: list[str] = []
    for upload in files:
        name = clean_filename(upload.filename or "untitled")
        if name.startswith("."):
            continue  # .DS_Store and friends from dropped folders
        data = await upload.read(config.MAX_UPLOAD_BYTES + 1)
        if len(data) > config.MAX_UPLOAD_BYTES:
            skipped.append(f"{name} (larger than {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB)")
            continue
        try:
            extracted = await asyncio.to_thread(extract_document, name, data)
        except UnsupportedDocumentError:
            skipped.append(f"{name} (unsupported type)")
            continue
        except Exception:  # noqa: BLE001 - corrupt files etc.
            skipped.append(f"{name} (could not be read)")
            continue
        if not extracted.text.strip():
            skipped.append(f"{name} (no text found)")
            continue
        documents.append(
            CaseDocument(
                id=f"d{len(documents) + 1}",
                filename=extracted.filename,
                text=extracted.text,
                word_count=extracted.word_count,
                est_tokens=extracted.est_tokens,
            )
        )
    if not documents:
        kinds = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise HTTPException(400, f"No readable documents. Supported types: {kinds}.")
    return _registry(request).create(documents, skipped).case


@router.get("", response_model=list[CaseListItem])
async def list_cases(request: Request) -> list[CaseListItem]:
    registry = _registry(request)
    items = {item.id: item for item in registry.store.list()}
    for case_id, controller in registry.live.items():
        items[case_id] = summarize_case(controller.case)
    return sorted(items.values(), key=lambda i: i.created_at, reverse=True)


@router.get("/{case_id}", response_model=Case)
async def get_case(case_id: str, request: Request) -> Case:
    return _controller(request, case_id).case


@router.delete("/{case_id}", status_code=204)
async def delete_case(case_id: str, request: Request) -> None:
    try:
        found = _registry(request).delete(case_id)
    except CaseStateError as exc:
        raise _conflict(exc) from exc
    if not found:
        raise HTTPException(404, "Case not found")


@router.get("/{case_id}/events")
async def case_events(
    case_id: str, request: Request, after: int = -1, last_event_id: str | None = Header(default=None)
) -> StreamingResponse:
    controller = _controller(request, case_id)
    if last_event_id is not None:
        epoch, _, index = last_event_id.partition(":")
        # An id from another epoch belongs to a controller that no longer exists: replay everything.
        after = max(after, int(index)) if epoch == controller.epoch and index.isdigit() else -1

    async def stream() -> AsyncIterator[str]:
        yield "retry: 2000\n\n"
        async for event in controller.subscribe(after):
            if await request.is_disconnected():
                return
            if event is None:
                yield ": keep-alive\n\n"
                continue
            yield f"id: {controller.epoch}:{event['id']}\ndata: {json.dumps(event)}\n\n"

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.post("/{case_id}/retry", response_model=Case)
async def retry(case_id: str, request: Request) -> Case:
    try:
        return await _controller(request, case_id).retry()
    except CaseStateError as exc:
        raise _conflict(exc) from exc


@router.post("/{case_id}/side", response_model=Case)
async def set_side(case_id: str, body: SideIn, request: Request) -> Case:
    try:
        return await _controller(request, case_id).set_side(body.side)
    except CaseStateError as exc:
        raise _conflict(exc) from exc


@router.post("/{case_id}/brief", response_model=list[BriefMessage])
async def brief(case_id: str, body: BriefIn, request: Request) -> list[BriefMessage]:
    try:
        return await _controller(request, case_id).brief(body.text)
    except CaseStateError as exc:
        raise _conflict(exc) from exc
    except Exception as exc:  # noqa: BLE001 - an API failure; nothing was recorded
        raise HTTPException(502, f"Couldn't get a reply: {exc}") from exc


@router.get("/{case_id}/estimate")
async def estimate(
    case_id: str,
    request: Request,
    n_sims: int = Query(default=8, ge=2, le=16),
    max_rounds: int = Query(default=6, ge=2, le=12),
) -> dict[str, float]:
    case = _controller(request, case_id).case
    return {
        "explore_usd": round(estimate_explore_usd(case, n_sims, max_rounds), 2),
        "strategy_usd": round(estimate_strategy_usd(case, max_rounds), 2),
    }


@router.post("/{case_id}/explore", response_model=Case)
async def explore(case_id: str, settings: ExploreSettings, request: Request) -> Case:
    controller = _controller(request, case_id)
    try:
        controller.explore(settings)
    except CaseStateError as exc:
        raise _conflict(exc) from exc
    return controller.case


@router.post("/{case_id}/explore/stop", response_model=Case)
async def stop_explore(case_id: str, request: Request) -> Case:
    controller = _controller(request, case_id)
    try:
        await controller.stop_exploration()
    except CaseStateError as exc:
        raise _conflict(exc) from exc
    return controller.case


@router.post("/{case_id}/explore/retry-failed", response_model=Case)
async def retry_failed(case_id: str, request: Request) -> Case:
    controller = _controller(request, case_id)
    try:
        controller.retry_failed()
    except CaseStateError as exc:
        raise _conflict(exc) from exc
    return controller.case


@router.post("/{case_id}/prepare", response_model=Case)
async def prepare(case_id: str, request: Request) -> Case:
    controller = _controller(request, case_id)
    try:
        controller.prepare_learning()
    except CaseStateError as exc:
        raise _conflict(exc) from exc
    return controller.case


@router.post("/{case_id}/advance", response_model=Case)
async def advance(case_id: str, request: Request) -> Case:
    try:
        return await _controller(request, case_id).advance()
    except CaseStateError as exc:
        raise _conflict(exc) from exc


@router.post("/{case_id}/quiz/answers", response_model=QuizAnswer)
async def answer(case_id: str, body: AnswerIn, request: Request) -> QuizAnswer:
    try:
        return await _controller(request, case_id).answer(body.question_id, body.choice, body.attempt)
    except CaseStateError as exc:
        raise _conflict(exc) from exc


@router.post("/{case_id}/strategies", response_model=StrategyTest, status_code=201)
async def test_strategy(case_id: str, body: StrategyIn, request: Request) -> StrategyTest:
    try:
        return _controller(request, case_id).test_strategy(body.text)
    except CaseStateError as exc:
        raise _conflict(exc) from exc


@router.post("/{case_id}/strategies/{test_id}/stop", response_model=Case)
async def stop_strategy(case_id: str, test_id: str, request: Request) -> Case:
    controller = _controller(request, case_id)
    try:
        await controller.stop_strategy(test_id)
    except CaseStateError as exc:
        raise _conflict(exc) from exc
    return controller.case
