"""Deprecated legacy alias: /api/pathfinder/plan (use POST /api/v1/plan)."""

from __future__ import annotations

from typing import Any

import anyio
from fastapi import APIRouter, HTTPException, Response

from app.api.v1 import execute_plan
from app.schemas.schemas import PathPlanRequest, PathPlanResponse

router = APIRouter(prefix="/api/pathfinder", tags=["pathfinder-deprecated"])


@router.post("/plan", response_model=PathPlanResponse)
async def plan_traversal(request: PathPlanRequest, response: Response) -> dict[str, Any]:
    response.headers["Deprecation"] = "true"
    response.headers["X-API-Warn"] = "Deprecated; migrate to POST /api/v1/plan"
    try:
        return await anyio.to_thread.run_sync(execute_plan, request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
