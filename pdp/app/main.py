"""FastAPI Policy Decision Point (PDP) application factory."""

from fastapi import FastAPI

from pdp.app.config import PDPSettings
from pdp.app.deps import PDPContainer
from pdp.app.risk.engine import RuleBasedRiskEngine
from pdp.app.routes import challenge, collector, evaluate, health, metrics, telemetry, trap
from pdp.app.store.base import SessionStore


def create_app(
    settings: PDPSettings | None = None,
    store: SessionStore | None = None,
    risk_engine: RuleBasedRiskEngine | None = None,
) -> FastAPI:
    """Create and configure the FastAPI PDP application."""
    app = FastAPI(
        title="Privacy-Aware Adaptive Passive CAPTCHA PDP",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
    )
    app.state.container = PDPContainer.build(
        settings=settings,
        store=store,
        risk_engine=risk_engine,
    )

    app.include_router(health.router)
    app.include_router(evaluate.router)
    app.include_router(telemetry.router)
    app.include_router(metrics.router)
    app.include_router(trap.router)
    app.include_router(challenge.router)
    app.include_router(collector.router)
    return app
