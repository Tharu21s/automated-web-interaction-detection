"""Session initialization and privacy-preserving coarse telemetry routes."""

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError

from pdp.app.risk.features import CoarseTelemetrySummary
from pdp.app.security.csrf import CSRFError, validate_origin_or_referer
from pdp.app.security.privacy import compute_client_hash, resolve_client_ip
from pdp.app.security.tokens import (
    MixedAuthError,
    TokenError,
    build_session_cookie,
    extract_auth_context,
    mint_token,
    new_session_id,
    verify_token,
)

router = APIRouter(prefix="/_mw/api/v1", tags=["telemetry"])

MAX_TELEMETRY_BYTES = 4096


class TelemetryPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    window_ms: StrictInt = Field(ge=1, le=3_600_000)
    summary: CoarseTelemetrySummary


@router.post("/session/init")
async def session_init(request: Request, response: Response) -> dict[str, Any]:
    container = request.app.state.container
    cfg = container.settings
    secret = cfg.hmac_secret.get_secret_value()

    raw_body = await request.body()
    if len(raw_body) > 512:
        raise HTTPException(status_code=413, detail="Request body too large")

    cookie_tok = request.cookies.get(cfg.cookie_name)
    header_tok = request.headers.get(cfg.api_token_header)
    try:
        auth = extract_auth_context(cookie_tok, header_tok)
    except MixedAuthError:
        raise HTTPException(status_code=400, detail="Mixed authentication methods not allowed")

    if auth.channel == "browser_cookie" and auth.token:
        raise HTTPException(status_code=400, detail="Browser session already active")

    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    is_browser = bool((origin and origin.strip()) or (referer and referer.strip()))

    if is_browser:
        try:
            validate_origin_or_referer(origin, referer, cfg.allowed_origins)
        except CSRFError:
            raise HTTPException(status_code=403, detail="Origin or Referer validation failed")

    peer_ip = request.client.host if request.client else None
    client_ip = resolve_client_ip(
        peer_ip,
        request.headers.get("x-client-ip"),
        cfg.trusted_proxy_cidrs,
    )
    client_hash = compute_client_hash(client_ip, secret)

    sid = new_session_id()
    token, _ = mint_token(sid, secret, cfg.session_ttl_seconds)
    container.store.create(sid, client_hash)
    container.metrics.inc("sessions_created")

    if is_browser:
        response.headers["Set-Cookie"] = build_session_cookie(
            cfg.cookie_name,
            token,
            secure=cfg.cookie_secure,
        )
        return {
            "status": "initialized",
            "expires_in": cfg.session_ttl_seconds,
            "auth_channel": "browser_cookie",
        }

    response.headers[cfg.api_token_header] = token
    return {
        "session_token": token,
        "expires_in": cfg.session_ttl_seconds,
        "auth_channel": "api_header",
    }


@router.post("/telemetry")
async def ingest_telemetry(request: Request) -> dict[str, Any]:
    container = request.app.state.container
    cfg = container.settings
    secret = cfg.hmac_secret.get_secret_value()

    raw_body = await request.body()
    if len(raw_body) > MAX_TELEMETRY_BYTES:
        container.metrics.inc("telemetry_rejected")
        raise HTTPException(status_code=413, detail="Telemetry payload too large")

    cookie_tok = request.cookies.get(cfg.cookie_name)
    header_tok = request.headers.get(cfg.api_token_header)
    try:
        auth = extract_auth_context(cookie_tok, header_tok)
    except MixedAuthError:
        container.metrics.inc("telemetry_rejected")
        raise HTTPException(status_code=400, detail="Mixed authentication methods not allowed")

    if auth.channel == "none" or not auth.token:
        container.metrics.inc("telemetry_rejected")
        raise HTTPException(status_code=401, detail="Missing session token")

    if auth.channel == "browser_cookie":
        try:
            validate_origin_or_referer(
                request.headers.get("origin"),
                request.headers.get("referer"),
                cfg.allowed_origins,
            )
        except CSRFError:
            container.metrics.inc("telemetry_rejected")
            raise HTTPException(status_code=403, detail="CSRF validation failed")

    try:
        token_payload = verify_token(auth.token, secret)
    except TokenError:
        container.metrics.inc("telemetry_rejected")
        raise HTTPException(status_code=401, detail="Invalid or expired session token")

    try:
        parsed_json = json.loads(raw_body.decode("utf-8"))
        telemetry = TelemetryPayload.model_validate(parsed_json)
    except (UnicodeDecodeError, json.JSONDecodeError, ValidationError):
        container.store.update(
            token_payload.sid,
            lambda rec: setattr(rec, "telemetry_status", "rejected_invalid"),
        )
        container.metrics.inc("telemetry_rejected")
        raise HTTPException(status_code=422, detail="Invalid telemetry schema")

    summary_dict = telemetry.summary.model_dump()

    def _store_summary(rec: Any) -> None:
        rec.latest_summary = summary_dict
        rec.telemetry_status = "received"

    updated = container.store.update(token_payload.sid, _store_summary)
    if updated is None:
        container.metrics.inc("telemetry_rejected")
        raise HTTPException(status_code=401, detail="Session expired or not found")

    container.metrics.inc("telemetry_accepted")
    return {"status": "recorded"}
