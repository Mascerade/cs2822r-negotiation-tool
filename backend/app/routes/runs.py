from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..engine import RunController, RunRegistry, RunStateError
from ..schemas import CoachNoteIn, Run, RunListItem, RunSetup, TranscriptEntry
from ..storage import summarize_run

router = APIRouter(prefix="/api/runs", tags=["runs"])


def _registry(request: Request) -> RunRegistry:
    return request.app.state.registry


def _live(request: Request, run_id: str) -> RunController:
    controller = _registry(request).controller(run_id)
    if controller is None:
        raise HTTPException(404, "Run is not active")
    return controller


@router.post("", response_model=Run, status_code=201)
async def create_run(setup: RunSetup, request: Request) -> Run:
    return _registry(request).create(setup).run


@router.get("", response_model=list[RunListItem])
async def list_runs(request: Request) -> list[RunListItem]:
    registry = _registry(request)
    items = {item.id: item for item in registry.store.list()}
    for run_id, controller in registry.live.items():
        items[run_id] = summarize_run(controller.run)
    return sorted(items.values(), key=lambda i: i.created_at, reverse=True)


@router.get("/{run_id}", response_model=Run)
async def get_run(run_id: str, request: Request) -> Run:
    run = _registry(request).get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    return run


@router.delete("/{run_id}", status_code=204)
async def delete_run(run_id: str, request: Request) -> None:
    registry = _registry(request)
    controller = registry.controller(run_id)
    if controller and controller.run.status not in ("complete", "error"):
        raise HTTPException(409, "Stop the run before deleting it")
    registry.live.pop(run_id, None)
    if not registry.store.delete(run_id) and controller is None:
        raise HTTPException(404, "Run not found")


@router.get("/{run_id}/events")
async def run_events(
    run_id: str,
    request: Request,
    after: int = -1,
    last_event_id: str | None = Header(default=None),
) -> StreamingResponse:
    controller = _registry(request).controller(run_id)
    if controller is None:
        raise HTTPException(404, "Run is not active; fetch it with GET /api/runs/{id}")
    if last_event_id is not None and last_event_id.isdigit():
        after = max(after, int(last_event_id))

    async def stream() -> AsyncIterator[str]:
        yield "retry: 2000\n\n"
        async for event in controller.subscribe(after):
            if await request.is_disconnected():
                return
            if event is None:
                yield ": keep-alive\n\n"
                continue
            yield f"id: {event['id']}\ndata: {json.dumps(event)}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _control(request: Request, run_id: str, action: str) -> Run:
    controller = _live(request, run_id)
    try:
        await getattr(controller, action)()
    except RunStateError as exc:
        raise HTTPException(409, str(exc)) from exc
    return controller.run


@router.post("/{run_id}/pause", response_model=Run)
async def pause_run(run_id: str, request: Request) -> Run:
    return await _control(request, run_id, "pause")


@router.post("/{run_id}/resume", response_model=Run)
async def resume_run(run_id: str, request: Request) -> Run:
    return await _control(request, run_id, "resume")


@router.post("/{run_id}/stop", response_model=Run)
async def stop_run(run_id: str, request: Request) -> Run:
    return await _control(request, run_id, "stop")


@router.post("/{run_id}/notes", response_model=TranscriptEntry, status_code=201)
async def add_note(run_id: str, note: CoachNoteIn, request: Request) -> TranscriptEntry:
    controller = _live(request, run_id)
    try:
        return await controller.add_note(note.target_role, note.text)
    except RunStateError as exc:
        raise HTTPException(409, str(exc)) from exc
