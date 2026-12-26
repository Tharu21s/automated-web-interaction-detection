"""Aggregate-only metrics endpoint and authenticated internal management routes."""

import hmac
from typing import Any

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(tags=["metrics"])


def _require_metrics_auth(request: Request) -> Any:
    container = request.app.state.container
    cfg = container.settings
    if cfg.metrics_auth_required or cfg.metrics_token is not None:
        if cfg.metrics_token is None:
            raise HTTPException(status_code=403, detail="Metrics authentication required")
        expected = cfg.metrics_token.get_secret_value()
        provided = request.headers.get("x-internal-metrics-token")
        if not provided or not hmac.compare_digest(provided, expected):
            raise HTTPException(status_code=403, detail="Metrics authentication required")
    return container


@router.get("/_mw/api/v1/metrics")
async def get_metrics(request: Request) -> dict[str, Any]:
    container = _require_metrics_auth(request)
    return container.metrics.snapshot(active_sessions=container.store.size())


@router.post("/_mw/api/v1/metrics/clear-events")
async def clear_metrics_events(request: Request) -> dict[str, str]:
    container = _require_metrics_auth(request)
    if not container.metrics.clear_events():
        raise HTTPException(status_code=503, detail="Persistence unavailable")
    return {"status": "ok"}


@router.post("/_mw/api/v1/metrics/reset")
async def reset_metrics(request: Request) -> dict[str, str]:
    container = _require_metrics_auth(request)
    if not container.metrics.reset_all():
        raise HTTPException(status_code=503, detail="Persistence unavailable")
    return {"status": "ok"}
