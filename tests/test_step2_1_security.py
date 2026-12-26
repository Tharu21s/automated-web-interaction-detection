"""Focused unit tests for Milestone 2 Step 2.1 (Config, Privacy, Tokens, CSRF)."""

import sys
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pdp.app.config import PDPSettings  # noqa: E402
from pdp.app.security.csrf import (  # noqa: E402
    CSRFError,
    mint_challenge_csrf,
    validate_origin_or_referer,
    verify_challenge_csrf,
)
from pdp.app.security.privacy import compute_client_hash, resolve_client_ip  # noqa: E402
from pdp.app.security.tokens import (  # noqa: E402
    MixedAuthError,
    TokenError,
    build_session_cookie,
    extract_auth_context,
    mint_token,
    new_session_id,
    rotate_token,
    verify_token,
)

SECRET = "test-super-secret-key-32bytes-min-9x"


def test_config_requires_strong_secret_and_masks_repr(monkeypatch):
    monkeypatch.delenv("PDP_HMAC_SECRET", raising=False)
    # Missing secret rejected
    with pytest.raises(ValidationError):
        PDPSettings()

    # Short / weak / placeholder / low-entropy secrets rejected
    for bad in [
        "short-secret",
        "dev-ephemeral-secret-change-in-production",
        "a" * 40,
    ]:
        with pytest.raises(ValidationError):
            PDPSettings(hmac_secret=bad)

    cfg = PDPSettings(hmac_secret=SECRET)
    assert cfg.evaluate_deadline_ms == 80
    assert cfg.max_concurrent_evaluations == 64
    assert cfg.session_ttl_seconds == 1800
    assert cfg.cookie_name == "_mw_sid"
    assert cfg.cookie_secure is False
    assert cfg.trusted_proxy_cidrs == ["127.0.0.1/32", "::1/128"]
    # SecretStr masks secret in repr/str
    assert SECRET not in repr(cfg)
    assert SECRET not in str(cfg)


def test_trusted_proxy_ip_resolution_and_narrow_cidrs():
    # Wildcard CIDR rejected by config
    with pytest.raises(ValidationError):
        PDPSettings(hmac_secret=SECRET, trusted_proxy_cidrs=["0.0.0.0/0"])

    # Narrowly scoped proxy subnet / loopback only
    cidrs = ["127.0.0.1/32", "172.28.0.10/32"]
    assert resolve_client_ip("172.28.0.10", "203.0.113.45", cidrs) == "203.0.113.45"
    # Private IP outside the exact trusted proxy address cannot spoof X-Client-IP
    assert resolve_client_ip("172.28.0.99", "203.0.113.45", cidrs) == "172.28.0.99"
    # Untrusted public peer spoofing X-Client-IP -> header ignored
    assert resolve_client_ip("198.51.100.9", "203.0.113.45", cidrs) == "198.51.100.9"
    # Comma-separated chain rejected even from trusted proxy
    assert resolve_client_ip("172.28.0.10", "203.0.113.45, 10.0.0.1", cidrs) == "172.28.0.10"


def test_daily_salted_client_hash_rotation():
    h_day1_a = compute_client_hash("203.0.113.45", SECRET, day_utc=date(2026, 12, 11))
    h_day1_b = compute_client_hash("203.0.113.45", SECRET, day_utc=date(2026, 12, 11))
    h_day2 = compute_client_hash("203.0.113.45", SECRET, day_utc=date(2026, 12, 12))
    assert h_day1_a == h_day1_b
    assert len(h_day1_a) == 16
    assert h_day1_a != h_day2
    assert "203.0.113.45" not in h_day1_a


def test_hmac_token_mint_verify_tamper_expiry_and_rotation():
    sid = new_session_id()
    tok, exp = mint_token(sid, SECRET, ttl_seconds=600, now=1_700_000_000)
    payload = verify_token(tok, SECRET, now=1_700_000_100)
    assert payload.sid == sid
    assert payload.exp == exp

    parts = tok.split(".")
    tampered = f"{parts[0]}.{parts[1]}.{'A' * len(parts[2])}"
    with pytest.raises(TokenError):
        verify_token(tampered, SECRET, now=1_700_000_100)

    with pytest.raises(TokenError, match="expired"):
        verify_token(tok, SECRET, now=1_700_000_600)

    new_sid, new_tok, _ = rotate_token(tok, SECRET, ttl_seconds=600, now=1_700_000_100)
    assert new_sid != sid
    assert new_tok != tok
    assert verify_token(new_tok, SECRET, now=1_700_000_200).sid == new_sid


def test_auth_channel_separation_and_cookie_flags():
    assert extract_auth_context("cookie-tok", None).channel == "browser_cookie"
    assert extract_auth_context(None, "hdr-tok").channel == "api_header"
    assert extract_auth_context(None, None).channel == "none"

    with pytest.raises(MixedAuthError):
        extract_auth_context("cookie-tok", "hdr-tok")

    http_cookie = build_session_cookie("_mw_sid", "abc", secure=False)
    assert "HttpOnly" in http_cookie
    assert "SameSite=Lax" in http_cookie
    assert "Secure" not in http_cookie

    https_cookie = build_session_cookie("_mw_sid", "abc", secure=True)
    assert "Secure" in https_cookie


def test_strict_origin_and_referer_csrf():
    allowed = ["http://127.0.0.1:8080", "https://app.example.com"]

    assert validate_origin_or_referer("http://127.0.0.1:8080", None, allowed) == "http://127.0.0.1:8080"
    with pytest.raises(CSRFError):
        validate_origin_or_referer("https://evil.example", "http://127.0.0.1:8080/login", allowed)

    assert (
        validate_origin_or_referer(None, "https://app.example.com/login?next=/", allowed)
        == "https://app.example.com"
    )
    with pytest.raises(CSRFError, match="Missing both"):
        validate_origin_or_referer(None, None, allowed)


def test_challenge_csrf_nonce():
    sid = "sess-123"
    csrf = mint_challenge_csrf(sid, SECRET, ttl_seconds=300, now=1_700_000_000)
    verify_challenge_csrf(csrf, sid, SECRET, now=1_700_000_050)

    with pytest.raises(CSRFError):
        verify_challenge_csrf(csrf, "other-sess", SECRET, now=1_700_000_050)

    with pytest.raises(CSRFError, match="expired"):
        verify_challenge_csrf(csrf, sid, SECRET, now=1_700_000_301)
