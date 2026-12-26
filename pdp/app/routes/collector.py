"""Serves the privacy-preserving browser telemetry collector script."""

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import Response

router = APIRouter(tags=["collector"])

_COLLECTOR_PATH = Path(__file__).resolve().parent.parent / "static" / "collector.js"


@router.get("/_mw/collector.js")
async def get_collector_js() -> Response:
    content = _COLLECTOR_PATH.read_text(encoding="utf-8")
    return Response(
        content=content,
        media_type="application/javascript; charset=utf-8",
        headers={"Cache-Control": "public, max-age=300"},
    )
