"""Policy evaluation endpoint with bounded concurrency and 80ms deadline."""

import asyncio
import time
from typing import Any

import anyio
from fastapi import APIRouter, HTTPException, Request, Response

from pdp.app.risk.engine import RiskDecision, RiskEvaluationInput
from pdp.app.risk.features import CoarseTelemetrySummary
from pdp.app.security.privacy import _is_trusted_proxy, compute_client_hash, resolve_client_ip
from pdp.app.security.tokens import (
    MixedAuthError,
    TokenError,
    build_session_cookie,
    extract_auth_context,
    mint_token,
    new_session_id,
    verify_token,
)

router = APIRouter(prefix="/api/v1", tags=["evaluate"])

_AUTOMATED_UA_MARKERS = (
    "curl/",
    "python-requests",
    "python-httpx",
    "httpx",
    "headlesschrome",
    "playwright",
    "puppeteer",
    "selenium",
    "wget/",
)


def _is_automated_ua(user_agent: str | None) -> bool:
    if not user_agent:
        return False
    ua_lower = user_agent[:256].lower()
    return any(marker in ua_lower for marker in _AUTOMATED_UA_MARKERS)


@router.post("/evaluate")
async def evaluate_request(request: Request, response: Response) -> dict[str, Any]:
    """Evaluate request/session risk within an 80 ms deadline and bounded concurrency.

    Note: Cancelling an awaiting coroutine on TimeoutError does not terminate an
    already-running synchronous worker thread. Bounded semaphore + CapacityLimiter
    (max 64) and O(1) risk arithmetic prevent threadpool exhaustion.
    """
    container = request.app.state.container
    cfg = container.settings
    secret = cfg.hmac_secret.get_secret_value()

    container.metrics.inc("requests_total")

    cookie_tok = request.cookies.get(cfg.cookie_name)
    header_tok = request.headers.get(cfg.api_token_header)
    try:
        auth = extract_auth_context(cookie_tok, header_tok)
    except MixedAuthError:
        raise HTTPException(status_code=400, detail="Mixed authentication methods not allowed")

    peer_ip = request.client.host if request.client else None
    trusted_proxy = bool(peer_ip and _is_trusted_proxy(peer_ip, cfg.trusted_proxy_cidrs))
    raw_method = request.headers.get("x-original-method") if trusted_proxy else None
    request_method = (
        "GET"
        if (raw_method is not None and raw_method.strip().upper() == "GET")
        else "POST"
    )
    client_ip = resolve_client_ip(
        peer_ip,
        request.headers.get("x-client-ip"),
        cfg.trusted_proxy_cidrs,
    )
    client_hash = compute_client_hash(client_ip, secret)

    sid: str | None = None
    new_cookie_token: str | None = None

    if auth.channel == "api_header":
        if not auth.token:
            raise HTTPException(status_code=401, detail="Invalid API session token")
        try:
            sid = verify_token(auth.token, secret).sid
        except TokenError:
            raise HTTPException(status_code=401, detail="Invalid or expired API session token")
        if container.store.get(sid) is None:
            raise HTTPException(status_code=401, detail="API session expired or not found")
    elif auth.channel == "browser_cookie" and auth.token:
        try:
            candidate_sid = verify_token(auth.token, secret).sid
            if container.store.get(candidate_sid) is not None:
                sid = candidate_sid
        except TokenError:
            sid = None

    if sid is None:
        sid = new_session_id()
        new_cookie_token, _ = mint_token(sid, secret, cfg.session_ttl_seconds)
        container.store.create(sid, client_hash)
        container.metrics.inc("sessions_created")

    now_mono = time.monotonic()
    risk_cfg = container.risk_engine.config
    roll_window = risk_cfg.get_rolling_window_seconds
    max_ts = risk_cfg.get_rolling_max_timestamps

    def _increment_req(rec: Any) -> None:
        rec.req_count += 1
        if request_method == "GET":
            cutoff = now_mono - roll_window
            pruned = [t for t in rec.get_req_timestamps if t >= cutoff]
            pruned.append(now_mono)
            if len(pruned) > max_ts:
                pruned = pruned[-max_ts:]
            rec.get_req_timestamps = pruned

    session = container.store.update(sid, _increment_req)
    if session is None:
        # Handle race where session expired between get() and update()
        sid = new_session_id()
        new_cookie_token, _ = mint_token(sid, secret, cfg.session_ttl_seconds)
        container.store.create(sid, client_hash)
        container.metrics.inc("sessions_created")
        session = container.store.update(sid, _increment_req)

    assert session is not None
    summary_obj = (
        CoarseTelemetrySummary(**session.latest_summary)
        if session.latest_summary is not None
        else None
    )
    window_sec = max(now_mono - session.created_at, 1.0)
    get_roll_count = len(session.get_req_timestamps)
    get_roll_window = (
        max(now_mono - session.get_req_timestamps[0], 1.0)
        if get_roll_count > 0
        else 1.0
    )
    eval_input = RiskEvaluationInput(
        req_count=session.req_count,
        window_seconds=window_sec,
        error_4xx_count=session.error_4xx_count,
        user_agent_automated=_is_automated_ua(request.headers.get("user-agent")),
        trap_triggered=False,
        verified=session.verified,
        summary=summary_obj,
        request_method=request_method,
        get_rolling_count=get_roll_count,
        get_rolling_window_seconds=get_roll_window,
    )

    deadline_sec = cfg.evaluate_deadline_ms / 1000.0
    if not container.try_reserve_worker():
        container.metrics.record_evaluation(
            decision="ALLOW",
            reason_codes=["EVALUATE_TIMEOUT_FAIL_OPEN"],
            method=request_method,
            is_timeout=True,
        )
        response.status_code = 200
        response.headers["X-Decision-Tier"] = "allow-timeout"
        if new_cookie_token:
            response.headers["Set-Cookie"] = build_session_cookie(
                cfg.cookie_name, new_cookie_token, secure=cfg.cookie_secure
            )
        return {
            "decision": "ALLOW",
            "risk_score": 0.0,
            "reason_codes": ["EVALUATE_TIMEOUT_FAIL_OPEN"],
        }

    slot_released = False
    worker_started = False

    def _release_once() -> None:
        nonlocal slot_released
        if not slot_released:
            slot_released = True
            container.release_worker()

    def _run_bounded() -> RiskDecision:
        nonlocal worker_started
        worker_started = True
        try:
            return container.risk_engine.evaluate(eval_input)
        finally:
            _release_once()

    try:
        decision: RiskDecision = await asyncio.wait_for(
            anyio.to_thread.run_sync(_run_bounded, abandon_on_cancel=True),
            timeout=deadline_sec,
        )
    except TimeoutError:
        container.metrics.record_evaluation(
            decision="ALLOW",
            reason_codes=["EVALUATE_TIMEOUT_FAIL_OPEN"],
            method=request_method,
            is_timeout=True,
        )
        response.status_code = 200
        response.headers["X-Decision-Tier"] = "allow-timeout"
        if new_cookie_token:
            response.headers["Set-Cookie"] = build_session_cookie(
                cfg.cookie_name, new_cookie_token, secure=cfg.cookie_secure
            )
        return {
            "decision": "ALLOW",
            "risk_score": 0.0,
            "reason_codes": ["EVALUATE_TIMEOUT_FAIL_OPEN"],
        }
    except Exception:
        if not worker_started:
            _release_once()
        raise

    container.store.update(
        sid,
        lambda rec: setattr(rec, "risk_score", decision.risk_score),
    )

    if new_cookie_token:
        response.headers["Set-Cookie"] = build_session_cookie(
            cfg.cookie_name, new_cookie_token, secure=cfg.cookie_secure
        )

    if decision.decision == "BLOCK":
        response.status_code = 403
        response.headers["X-Decision-Tier"] = "block"
    elif decision.decision == "VERIFY":
        response.status_code = 401
        response.headers["X-Decision-Tier"] = "verify"
    else:
        response.status_code = 200
        response.headers["X-Decision-Tier"] = "allow"

    container.metrics.record_evaluation(
        decision=decision.decision,
        reason_codes=decision.reason_codes,
        method=request_method,
        risk_score=decision.risk_score,
        pdp_status=response.status_code,
    )

    return {
        "decision": decision.decision,
        "risk_score": decision.risk_score,
        "reason_codes": list(decision.reason_codes),
    }
