"""HMAC session-token generation, validation, rotation, and auth-channel separation."""

import base64
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from typing import Literal


class TokenError(ValueError):
    """Raised when an ephemeral session token is missing, malformed, tampered, or expired."""


class MixedAuthError(ValueError):
    """Raised when a request mixes browser cookie auth and API header auth."""


@dataclass(frozen=True)
class TokenPayload:
    sid: str
    exp: int


@dataclass(frozen=True)
class AuthContext:
    channel: Literal["browser_cookie", "api_header", "none"]
    token: str | None


def _b64u_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def new_session_id() -> str:
    """Generate a 128-bit URL-safe ephemeral session identifier."""
    return secrets.token_urlsafe(16)


def _sign(sid_b64: str, exp_b64: str, secret: str) -> str:
    msg = f"{sid_b64}.{exp_b64}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).digest()
    return _b64u_encode(sig)


def mint_token(
    sid: str,
    secret: str,
    ttl_seconds: int,
    now: int | None = None,
) -> tuple[str, int]:
    """Mint an ephemeral HMAC-SHA256 token formatted as ``sid_b64.exp_b64.sig_b64``."""
    issued_at = int(time.time()) if now is None else int(now)
    exp = issued_at + ttl_seconds
    sid_b64 = _b64u_encode(sid.encode("utf-8"))
    exp_b64 = _b64u_encode(str(exp).encode("ascii"))
    sig_b64 = _sign(sid_b64, exp_b64, secret)
    return f"{sid_b64}.{exp_b64}.{sig_b64}", exp


def verify_token(token: str, secret: str, now: int | None = None) -> TokenPayload:
    """Verify HMAC signature and expiration of an ephemeral session token."""
    if not token or len(token) > 512:
        raise TokenError("Invalid token length")
    parts = token.split(".")
    if len(parts) != 3:
        raise TokenError("Malformed token structure")

    sid_b64, exp_b64, sig_b64 = parts
    expected_sig = _sign(sid_b64, exp_b64, secret)
    if not hmac.compare_digest(sig_b64, expected_sig):
        raise TokenError("Invalid token signature")

    try:
        sid = _b64u_decode(sid_b64).decode("utf-8")
        exp = int(_b64u_decode(exp_b64).decode("ascii"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise TokenError("Corrupted token payload") from exc

    current_time = int(time.time()) if now is None else int(now)
    if current_time >= exp:
        raise TokenError("Token expired")

    return TokenPayload(sid=sid, exp=exp)


def rotate_token(
    old_token: str,
    secret: str,
    ttl_seconds: int,
    now: int | None = None,
) -> tuple[str, str, int]:
    """Verify ``old_token`` and mint a fresh session ID and token."""
    verify_token(old_token, secret, now=now)
    new_sid = new_session_id()
    new_tok, exp = mint_token(new_sid, secret, ttl_seconds, now=now)
    return new_sid, new_tok, exp


def extract_auth_context(
    cookie_token: str | None,
    header_token: str | None,
) -> AuthContext:
    """Enforce strict separation between browser cookie auth and API header auth."""
    has_cookie = bool(cookie_token and cookie_token.strip())
    has_header = bool(header_token and header_token.strip())

    if has_cookie and has_header:
        raise MixedAuthError("Cannot mix browser cookie and API header authentication")
    if has_cookie:
        return AuthContext(channel="browser_cookie", token=cookie_token.strip())
    if has_header:
        return AuthContext(channel="api_header", token=header_token.strip())
    return AuthContext(channel="none", token=None)


def build_session_cookie(
    cookie_name: str,
    token: str,
    secure: bool = False,
) -> str:
    """Build a session-scoped HttpOnly SameSite=Lax Set-Cookie header value."""
    parts = [f"{cookie_name}={token}", "HttpOnly", "SameSite=Lax", "Path=/"]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)
