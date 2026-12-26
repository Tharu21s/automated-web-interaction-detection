"""Decoy trap endpoint operating strictly in shadow mode (no auto-blocking)."""

import re
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from pdp.app.security.csrf import CSRFError, validate_origin_or_referer
from pdp.app.security.tokens import MixedAuthError, TokenError, extract_auth_context, verify_token

router = APIRouter(prefix="/_mw/api/v1", tags=["trap"])

_TRAP_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


@router.api_route("/trap/{trap_id}", methods=["GET", "POST"])
async def decoy_trap(trap_id: str, request: Request) -> dict[str, str]:
    """Record authenticated decoy trap interaction in shadow mode without blocking."""
    if not _TRAP_ID_RE.match(trap_id):
        raise HTTPException(status_code=400, detail="Invalid trap identifier")

    container = request.app.state.container
    cfg = container.settings
    secret = cfg.hmac_secret.get_secret_value()

    try:
        auth = extract_auth_context(
            request.cookies.get(cfg.cookie_name),
            request.headers.get(cfg.api_token_header),
        )
    except MixedAuthError:
        raise HTTPException(status_code=400, detail="Mixed authentication methods not allowed")

    if auth.channel == "none" or not auth.token:
        raise HTTPException(status_code=401, detail="Missing session token")

    if auth.channel == "browser_cookie":
        try:
            validate_origin_or_referer(
                request.headers.get("origin"),
                request.headers.get("referer"),
                cfg.allowed_origins,
            )
        except CSRFError:
            raise HTTPException(status_code=403, detail="CSRF validation failed")

    try:
        sid = verify_token(auth.token, secret).sid
    except TokenError:
        raise HTTPException(status_code=401, detail="Invalid or expired session token")

    def _inc_shadow(rec: Any) -> None:
        rec.trap_shadow_hits += 1

    updated = container.store.update(sid, _inc_shadow)
    if updated is None:
        raise HTTPException(status_code=401, detail="Session expired or unknown")

    container.metrics.record_event(
        event_type="trap_shadow_hit",
        decision="SHADOW",
        reason_codes=["SHADOW_TRAP_HIT"],
        method=request.method,
        counter_field="trap_shadow_hits",
    )
    return {"status": "ok"}
