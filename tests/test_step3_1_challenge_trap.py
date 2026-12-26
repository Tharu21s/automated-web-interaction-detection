"""Focused tests for Milestone 3 Step 3.1 (telemetry_status, shadow trap, accessible challenge)."""

import re
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pdp.app.config import PDPSettings  # noqa: E402
from pdp.app.main import create_app  # noqa: E402
from pdp.app.security.tokens import verify_token  # noqa: E402
from pdp.app.store.memory_ttl import InMemoryTTLSessionStore  # noqa: E402

SECRET = "test-super-secret-key-32bytes-min-9x"

VALID_TELEMETRY = {
    "window_ms": 5000,
    "summary": {
        "vel_var": 0.42,
        "curv_ent": 1.18,
        "pause_ratio": 0.23,
        "scroll_cadence": 0.8,
        "key_int_var": 120.5,
        "evt_count": 48,
        "dwell_ms": 3400,
    },
}


def _make_app(store: InMemoryTTLSessionStore | None = None):
    cfg = PDPSettings(
        hmac_secret=SECRET,
        allowed_origins=["http://127.0.0.1:8080"],
        trusted_proxy_cidrs=["127.0.0.1/32"],
    )
    return create_app(settings=cfg, store=store)


def test_telemetry_three_state_transitions_and_no_auto_penalty():
    store = InMemoryTTLSessionStore()
    client = TestClient(_make_app(store=store))

    tok = client.post("/_mw/api/v1/session/init").json()["session_token"]
    sid = verify_token(tok, SECRET).sid
    assert store.get(sid).telemetry_status == "pending"

    # Invalid telemetry marks rejected_invalid without blocking/penalizing evaluate
    r_bad = client.post(
        "/_mw/api/v1/telemetry",
        json={"window_ms": 5000, "summary": {"vel_var": 0.1}},
        headers={"X-Session-Token": tok},
    )
    assert r_bad.status_code == 422
    assert store.get(sid).telemetry_status == "rejected_invalid"

    r_eval = client.post(
        "/api/v1/evaluate",
        headers={"X-Session-Token": tok, "User-Agent": "Mozilla/5.0"},
    )
    assert r_eval.status_code == 200
    assert r_eval.json()["decision"] == "ALLOW"

    # Valid telemetry transitions to received
    r_ok = client.post(
        "/_mw/api/v1/telemetry",
        json=VALID_TELEMETRY,
        headers={"X-Session-Token": tok},
    )
    assert r_ok.status_code == 200
    assert store.get(sid).telemetry_status == "received"


def test_shadow_trap_records_hits_without_auto_blocking():
    store = InMemoryTTLSessionStore()
    client = TestClient(_make_app(store=store))

    # Bootstrap browser session via /evaluate
    r_init = client.post("/api/v1/evaluate", headers={"User-Agent": "Mozilla/5.0"})
    assert r_init.status_code == 200
    sid = verify_token(client.cookies.get("_mw_sid"), SECRET).sid

    # Trigger decoy trap (GET and POST) with valid Origin
    assert (
        client.get(
            "/_mw/api/v1/trap/decoy_link_1",
            headers={"Origin": "http://127.0.0.1:8080"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/_mw/api/v1/trap/decoy_api_2",
            headers={"Origin": "http://127.0.0.1:8080"},
        ).status_code
        == 200
    )
    assert client.get("/_mw/api/v1/trap/invalid!id").status_code == 400
    # Missing Origin on browser_cookie trap is rejected (403) without incrementing
    assert client.get("/_mw/api/v1/trap/decoy_link_1").status_code == 403

    assert store.get(sid).trap_shadow_hits == 2
    assert client.get("/_mw/api/v1/metrics").json()["trap_shadow_hits"] == 2

    # Must NOT automatically block on /api/v1/evaluate in shadow mode
    r_eval = client.post("/api/v1/evaluate", headers={"User-Agent": "Mozilla/5.0"})
    assert r_eval.status_code == 200
    assert r_eval.json()["decision"] == "ALLOW"


def test_challenge_dispatch_and_open_redirect_sanitization():
    client = TestClient(_make_app())

    r_get = client.get("/api/v1/challenge/dispatch?next=/search?q=mouse", follow_redirects=False)
    assert r_get.status_code == 302
    assert r_get.headers["location"] == "/_mw/challenge?next=/search%3Fq%3Dmouse&reason=verify"

    r_post = client.get(
        "/api/v1/challenge/dispatch?next=/login",
        headers={"X-Original-Method": "POST"},
        follow_redirects=False,
    )
    assert r_post.status_code == 302
    assert "reason=post_reverify" in r_post.headers["location"]

    r_json = client.get(
        "/api/v1/challenge/dispatch?next=/api/items",
        headers={"Accept": "application/json"},
    )
    assert r_json.status_code == 401
    assert r_json.json()["verify_url"] == "/_mw/challenge"

    for evil in ["//evil.com", "https://evil.com/phish", "/\\evil.com"]:
        r_evil = client.get(
            f"/_mw/challenge?next={evil}",
        )
        assert r_evil.status_code == 200
        assert 'name="next" value="/"' in r_evil.text


def test_accessible_challenge_csrf_rotation_and_verified_discount():
    store = InMemoryTTLSessionStore()
    client = TestClient(_make_app(store=store))

    r_page = client.get("/_mw/challenge?next=/login")
    assert r_page.status_code == 200
    html_text = r_page.text
    assert 'role="main"' in html_text
    assert 'role="form"' in html_text
    assert 'aria-live="polite"' in html_text
    assert 'id="human_confirm"' in html_text
    assert "<audio" not in html_text

    old_tok = client.cookies.get("_mw_sid")
    old_sid = verify_token(old_tok, SECRET).sid
    csrf_match = re.search(r'name="csrf_token" value="([^"]+)"', html_text)
    assert csrf_match is not None
    csrf_nonce = csrf_match.group(1)

    # Missing Origin/Referer -> 403
    r_no_origin = client.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf_nonce, "human_confirm": "1", "next": "/login"},
        follow_redirects=False,
    )
    assert r_no_origin.status_code == 403

    # Bad CSRF nonce -> 403
    r_bad_csrf = client.post(
        "/_mw/challenge/verify",
        data={"csrf_token": "bad.123.sig", "human_confirm": "1", "next": "/login"},
        headers={"Origin": "http://127.0.0.1:8080"},
        follow_redirects=False,
    )
    assert r_bad_csrf.status_code == 403

    # Missing confirmation -> 400
    r_unconfirmed = client.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf_nonce, "next": "/login"},
        headers={"Origin": "http://127.0.0.1:8080"},
        follow_redirects=False,
    )
    assert r_unconfirmed.status_code == 400

    # Valid submission -> 303 redirect, session rotated, verified=True, telemetry_status reset to pending
    r_ok = client.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf_nonce, "human_confirm": "1", "next": "/login"},
        headers={"Origin": "http://127.0.0.1:8080"},
        follow_redirects=False,
    )
    assert r_ok.status_code == 303
    assert r_ok.headers["location"] == "/login"

    new_tok = client.cookies.get("_mw_sid")
    assert new_tok != old_tok
    new_sid = verify_token(new_tok, SECRET).sid
    assert new_sid != old_sid
    assert store.get(old_sid) is None
    assert store.get(new_sid).verified is True
    assert store.get(new_sid).telemetry_status == "pending"

    # Verified discount applies on subsequent /evaluate (0.50 automated UA - 0.35 = 0.15 ALLOW)
    r_eval = client.post("/api/v1/evaluate", headers={"User-Agent": "python-httpx/0.28.1"})
    assert r_eval.status_code == 200
    assert "VERIFIED_DISCOUNT" in r_eval.json()["reason_codes"]
