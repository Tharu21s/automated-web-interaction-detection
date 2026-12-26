"""Accessible step-up micro-challenge and verification endpoints."""

import html
import time
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from pdp.app.security.csrf import (
    CSRFError,
    mint_challenge_csrf,
    validate_origin_or_referer,
    verify_challenge_csrf,
)
from pdp.app.security.privacy import compute_client_hash, resolve_client_ip
from pdp.app.security.rate_limit import check_sliding_window
from pdp.app.security.tokens import (
    TokenError,
    build_session_cookie,
    mint_token,
    new_session_id,
    rotate_token,
    verify_token,
)

router = APIRouter(tags=["challenge"])


def sanitize_next_url(raw_next: str | None) -> str:
    """Validate relative redirect target to prevent open-redirect and CR/LF attacks."""
    if not raw_next:
        return "/"
    candidate = raw_next.strip()
    if len(candidate) > 512 or not candidate.startswith("/"):
        return "/"
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in candidate):
        return "/"
    if candidate.startswith("//") or "\\" in candidate:
        return "/"
    return candidate


@router.get("/api/v1/challenge/dispatch")
async def dispatch_challenge(request: Request, next: str = "/") -> Response:
    """NGINX @step_up_challenge target separating GET navigations from POST/JSON calls."""
    container = request.app.state.container
    allowed, retry_after = container.challenge_dispatch_limiter.allow()
    if not allowed:
        container.metrics.record_event(
            event_type="rate_limited",
            decision="RATE_LIMIT",
            reason_codes=["DISPATCH_RATE_LIMIT"],
            method="GET",
            counter_field="challenge_rate_limited",
        )
        raise HTTPException(
            status_code=429,
            detail="Too many challenge dispatch requests",
            headers={"Retry-After": str(retry_after)},
        )

    safe_next = sanitize_next_url(next)
    accept = (request.headers.get("accept") or "").lower()
    orig_method = (request.headers.get("x-original-method") or "GET").upper()

    if "application/json" in accept:
        return JSONResponse(
            status_code=401,
            content={"verify_url": "/_mw/challenge", "reason": "verification_required"},
        )

    reason = "post_reverify" if orig_method == "POST" else "verify"
    location = f"/_mw/challenge?next={quote(safe_next, safe='/')}&reason={reason}"
    return RedirectResponse(url=location, status_code=302)


@router.get("/_mw/challenge", response_class=HTMLResponse)
async def get_challenge(request: Request, next: str = "/", reason: str = "verify") -> HTMLResponse:
    """Serve a keyboard- and screen-reader-accessible micro-challenge (zero PII)."""
    container = request.app.state.container
    cfg = container.settings
    secret = cfg.hmac_secret.get_secret_value()
    safe_next = sanitize_next_url(next)

    cookie_tok = request.cookies.get(cfg.cookie_name)
    sid: str | None = None
    new_cookie_tok: str | None = None

    if cookie_tok:
        try:
            candidate = verify_token(cookie_tok, secret).sid
            if container.store.get(candidate) is not None:
                sid = candidate
        except TokenError:
            sid = None

    if sid is None:
        allowed_new, retry_after = container.challenge_new_session_limiter.allow()
        if not allowed_new:
            container.metrics.record_event(
                event_type="rate_limited",
                decision="RATE_LIMIT",
                reason_codes=["NEW_SESSION_RATE_LIMIT"],
                method="GET",
                counter_field="challenge_rate_limited",
            )
            raise HTTPException(
                status_code=429,
                detail="Too many new challenge sessions requested; retry shortly",
                headers={"Retry-After": str(retry_after)},
            )
        peer_ip = request.client.host if request.client else None
        client_ip = resolve_client_ip(
            peer_ip,
            request.headers.get("x-client-ip"),
            cfg.trusted_proxy_cidrs,
        )
        client_hash = compute_client_hash(client_ip, secret)
        sid = new_session_id()
        new_cookie_tok, _ = mint_token(sid, secret, cfg.session_ttl_seconds)
        container.store.create(sid, client_hash)
        container.metrics.inc("sessions_created")

    now_mono = time.monotonic()
    get_allowed = True
    get_retry_after = 0

    def _record_challenge_get(rec: Any) -> None:
        nonlocal get_allowed, get_retry_after
        ok, retry, updated = check_sliding_window(
            rec.challenge_get_timestamps,
            now_mono,
            float(cfg.challenge_rate_window_seconds),
            cfg.challenge_session_get_limit,
            record=True,
        )
        get_allowed = ok
        get_retry_after = retry
        rec.challenge_get_timestamps = updated

    if container.store.update(sid, _record_challenge_get) is None:
        container.metrics.record_event(
            event_type="challenge_failed",
            decision="ERROR",
            reason_codes=["SESSION_MISSING_OR_EVICTED"],
            method="GET",
            counter_field="challenge_failed",
        )
        raise HTTPException(status_code=401, detail="Session expired or not found")
    if not get_allowed:
        container.metrics.record_event(
            event_type="rate_limited",
            decision="RATE_LIMIT",
            reason_codes=["CHALLENGE_GET_RATE_LIMIT"],
            method="GET",
            counter_field="challenge_rate_limited",
        )
        raise HTTPException(
            status_code=429,
            detail="Too many challenge page requests; please wait before retrying",
            headers={"Retry-After": str(get_retry_after)},
        )

    csrf_nonce = mint_challenge_csrf(sid, secret)
    container.metrics.record_event(
        event_type="challenge_served",
        decision="VERIFY",
        reason_codes=["CHALLENGE_SERVED"],
        method="GET",
        counter_field="challenge_served",
    )

    notice_text = (
        "Verification is required before submitting your form. After verifying, please re-submit."
        if reason == "post_reverify"
        else "Please complete this quick accessibility-friendly verification step to continue."
    )

    body = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Security Verification</title>
</head>
<body>
  <main role="main" aria-labelledby="verify-heading">
    <h1 id="verify-heading">Quick Verification</h1>
    <p id="verify-status" aria-live="polite">{html.escape(notice_text)}</p>
    <form method="post" action="/_mw/challenge/verify" role="form" aria-label="Accessibility-friendly verification">
      <input type="hidden" name="csrf_token" value="{html.escape(csrf_nonce)}">
      <input type="hidden" name="next" value="{html.escape(safe_next)}">
      <div>
        <input type="checkbox" id="human_confirm" name="human_confirm" value="1" required>
        <label for="human_confirm">I am a human visitor and wish to proceed</label>
      </div>
      <button type="submit">Continue</button>
    </form>
  </main>
</body>
</html>"""

    resp = HTMLResponse(content=body, status_code=200)
    if new_cookie_tok:
        resp.headers["Set-Cookie"] = build_session_cookie(
            cfg.cookie_name, new_cookie_tok, secure=cfg.cookie_secure
        )
    return resp


@router.post("/_mw/challenge/verify")
async def verify_challenge(request: Request) -> Response:
    """Validate CSRF, Origin/Referer, and micro-challenge; rotate session token."""
    container = request.app.state.container
    cfg = container.settings
    secret = cfg.hmac_secret.get_secret_value()

    try:
        validate_origin_or_referer(
            request.headers.get("origin"),
            request.headers.get("referer"),
            cfg.allowed_origins,
        )
    except CSRFError:
        container.metrics.record_event(
            event_type="challenge_failed",
            decision="ERROR",
            reason_codes=["CSRF_ORIGIN_REFERER_FAILED"],
            method="POST",
            counter_field="challenge_failed",
        )
        raise HTTPException(status_code=403, detail="CSRF origin validation failed")

    cookie_tok = request.cookies.get(cfg.cookie_name)
    if not cookie_tok:
        container.metrics.record_event(
            event_type="challenge_failed",
            decision="ERROR",
            reason_codes=["MISSING_SESSION_COOKIE"],
            method="POST",
            counter_field="challenge_failed",
        )
        raise HTTPException(status_code=401, detail="Missing session cookie")

    try:
        old_sid = verify_token(cookie_tok, secret).sid
    except TokenError as exc:
        if str(exc) == "Token expired":
            container.metrics.record_event(
                event_type="challenge_expired",
                decision="ERROR",
                reason_codes=["SESSION_TOKEN_EXPIRED"],
                method="POST",
                counter_field="challenge_expired",
            )
        else:
            container.metrics.record_event(
                event_type="challenge_failed",
                decision="ERROR",
                reason_codes=["INVALID_SESSION_TOKEN"],
                method="POST",
                counter_field="challenge_failed",
            )
        raise HTTPException(status_code=401, detail="Invalid or expired session cookie")

    old_rec = container.store.get(old_sid)
    if old_rec is None:
        container.metrics.record_event(
            event_type="challenge_failed",
            decision="ERROR",
            reason_codes=["SESSION_MISSING_OR_EVICTED"],
            method="POST",
            counter_field="challenge_failed",
        )
        raise HTTPException(status_code=401, detail="Session expired or not found")

    now_mono = time.monotonic()
    fail_allowed, fail_retry_after, _ = check_sliding_window(
        old_rec.challenge_fail_timestamps,
        now_mono,
        float(cfg.challenge_rate_window_seconds),
        cfg.challenge_session_fail_limit,
        record=False,
    )
    if not fail_allowed:
        container.metrics.record_event(
            event_type="rate_limited",
            decision="RATE_LIMIT",
            reason_codes=["CHALLENGE_VERIFY_RATE_LIMIT"],
            method="POST",
            counter_field="challenge_rate_limited",
        )
        raise HTTPException(
            status_code=429,
            detail="Too many failed verification attempts; please wait before retrying",
            headers={"Retry-After": str(fail_retry_after)},
        )

    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        data = await request.json()
    else:
        form = await request.form()
        data = dict(form)

    csrf_token = str(data.get("csrf_token", ""))
    human_confirm = str(data.get("human_confirm", ""))
    safe_next = sanitize_next_url(str(data.get("next", "/")))

    def _record_fail(rec: Any) -> None:
        _, _, updated = check_sliding_window(
            rec.challenge_fail_timestamps,
            now_mono,
            float(cfg.challenge_rate_window_seconds),
            cfg.challenge_session_fail_limit,
            record=True,
        )
        rec.challenge_fail_timestamps = updated

    try:
        verify_challenge_csrf(csrf_token, old_sid, secret)
    except CSRFError as exc:
        container.store.update(old_sid, _record_fail)
        if str(exc) == "Challenge CSRF token expired":
            container.metrics.record_event(
                event_type="challenge_expired",
                decision="ERROR",
                reason_codes=["CHALLENGE_CSRF_EXPIRED"],
                method="POST",
                counter_field="challenge_expired",
            )
        else:
            container.metrics.record_event(
                event_type="challenge_failed",
                decision="ERROR",
                reason_codes=["CHALLENGE_CSRF_INVALID"],
                method="POST",
                counter_field="challenge_failed",
            )
        raise HTTPException(status_code=403, detail="Invalid or expired challenge CSRF token")

    if human_confirm != "1":
        container.store.update(old_sid, _record_fail)
        container.metrics.record_event(
            event_type="challenge_failed",
            decision="ERROR",
            reason_codes=["MISSING_CONFIRMATION"],
            method="POST",
            counter_field="challenge_failed",
        )
        raise HTTPException(status_code=400, detail="Verification confirmation required")

    new_sid, new_tok, _ = rotate_token(cookie_tok, secret, cfg.session_ttl_seconds)
    rotated = container.store.rotate_if_present(
        old_sid,
        new_sid,
        old_rec.client_hash,
        verified=True,
    )
    if rotated is None:
        container.metrics.record_event(
            event_type="challenge_replay_rejected",
            decision="ERROR",
            reason_codes=["CHALLENGE_REPLAY_OR_ROTATED"],
            method="POST",
            counter_field="challenge_replay_rejected",
        )
        raise HTTPException(status_code=401, detail="Session expired or already rotated")

    container.metrics.record_event(
        event_type="challenge_verified",
        decision="ALLOW",
        reason_codes=["CHALLENGE_VERIFIED"],
        method="POST",
        counter_field="challenge_verified",
    )

    cookie_hdr = build_session_cookie(cfg.cookie_name, new_tok, secure=cfg.cookie_secure)
    accept = (request.headers.get("accept") or "").lower()
    if "application/json" in accept or "application/json" in content_type:
        resp: Response = JSONResponse(
            status_code=200,
            content={"status": "verified", "next": safe_next},
        )
    else:
        resp = RedirectResponse(url=safe_next, status_code=303)
    resp.headers["Set-Cookie"] = cookie_hdr
    return resp
