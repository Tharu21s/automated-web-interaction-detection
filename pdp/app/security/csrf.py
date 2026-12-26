"""Strict Origin/Referer CSRF validation and session-bound challenge nonces."""

import hashlib
import hmac
import secrets
import time
from collections.abc import Sequence
from urllib.parse import urlparse


class CSRFError(ValueError):
    """Raised when Origin/Referer or challenge CSRF nonce validation fails."""


def _normalize_origin(raw_url: str) -> str:
    parsed = urlparse(raw_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise CSRFError("Invalid origin URL")
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def validate_origin_or_referer(
    origin: str | None,
    referer: str | None,
    allowed_origins: Sequence[str],
) -> str:
    """Validate browser state-changing requests using strict Origin (Referer fallback).

    Rejects requests where both ``Origin`` and ``Referer`` are missing or do not
    match ``allowed_origins``.
    """
    normalized_allowed = {_normalize_origin(o) for o in allowed_origins}

    if origin is not None and origin.strip():
        candidate = _normalize_origin(origin)
        if candidate not in normalized_allowed:
            raise CSRFError(f"Origin not allowed: {candidate}")
        return candidate

    if referer is not None and referer.strip():
        candidate = _normalize_origin(referer)
        if candidate not in normalized_allowed:
            raise CSRFError(f"Referer not allowed: {candidate}")
        return candidate

    raise CSRFError("Missing both Origin and Referer headers")


def mint_challenge_csrf(
    sid: str,
    secret: str,
    ttl_seconds: int = 300,
    now: int | None = None,
) -> str:
    """Mint a session-bound HMAC CSRF nonce for the step-up challenge form."""
    issued = int(time.time()) if now is None else int(now)
    exp = issued + ttl_seconds
    nonce = secrets.token_hex(8)
    payload = f"{sid}|{nonce}|{exp}"
    sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{nonce}.{exp}.{sig}"


def verify_challenge_csrf(
    csrf_token: str,
    sid: str,
    secret: str,
    now: int | None = None,
) -> None:
    """Verify a session-bound challenge CSRF token."""
    parts = (csrf_token or "").split(".")
    if len(parts) != 3:
        raise CSRFError("Malformed challenge CSRF token")
    nonce, exp_str, sig = parts
    try:
        exp = int(exp_str)
    except ValueError as exc:
        raise CSRFError("Invalid challenge CSRF expiry") from exc

    payload = f"{sid}|{nonce}|{exp}"
    expected = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    if not hmac.compare_digest(sig, expected):
        raise CSRFError("Invalid challenge CSRF signature")

    current_time = int(time.time()) if now is None else int(now)
    if current_time >= exp:
        raise CSRFError("Challenge CSRF token expired")
