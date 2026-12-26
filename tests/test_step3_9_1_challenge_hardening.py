"""Step 3.9.1 tests for atomic challenge rotation and bounded abuse controls."""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from pdp.app.config import PDPSettings
from pdp.app.main import create_app
from pdp.app.store.memory_ttl import InMemoryTTLSessionStore


def _make_client(**overrides: object) -> TestClient:
    defaults: dict[str, object] = {
        "hmac_secret": "test-secret-key-at-least-32-bytes-long-for-step3-9-1",
        "trusted_proxy_cidrs": ["127.0.0.1/32"],
        "cookie_secure": False,
    }
    defaults.update(overrides)
    app = create_app(PDPSettings(**defaults))  # type: ignore[arg-type]
    return TestClient(app, client=("127.0.0.1", 50000))


def _extract_csrf(html_text: str) -> str:
    m = re.search(r'name="csrf_token" value="([^"]+)"', html_text)
    assert m is not None
    return m.group(1)


# ---------------------------------------------------------------------------
# 1. Atomic rotate_if_present & concurrent same-session verification
# ---------------------------------------------------------------------------


def test_store_rotate_if_present_concurrent_single_winner() -> None:
    store = InMemoryTTLSessionStore(maxsize=100, ttl_seconds=600)
    store.create("old_sid_1", "hash_1")

    def _attempt(i: int) -> bool:
        rec = store.rotate_if_present("old_sid_1", f"new_sid_{i}", "hash_1", verified=True)
        return rec is not None

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(_attempt, range(8)))

    assert sum(1 for ok in outcomes if ok) == 1
    assert store.get("old_sid_1") is None


def test_store_rotate_if_present_rejects_expired_and_revoked() -> None:
    clock = [100.0]
    store = InMemoryTTLSessionStore(maxsize=100, ttl_seconds=10, timer=lambda: clock[0])
    store.create("sid_exp", "h1")
    clock[0] += 11.0
    assert store.rotate_if_present("sid_exp", "sid_new_1", "h1", verified=True) is None
    assert store.get("sid_new_1") is None

    store.create("sid_rev", "h2")
    store.update("sid_rev", lambda r: setattr(r, "revoked", True))
    assert store.rotate_if_present("sid_rev", "sid_new_2", "h2", verified=True) is None


def test_concurrent_same_session_verify_single_winner_http() -> None:
    client = _make_client()
    r_ch = client.get("/_mw/challenge?next=/login&reason=verify")
    assert r_ch.status_code == 200
    csrf = _extract_csrf(r_ch.text)
    cookie = r_ch.cookies.get("_mw_sid")
    assert cookie

    def _submit(_: int) -> int:
        res = client.post(
            "/_mw/challenge/verify",
            data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
            headers={"Origin": "http://localhost:8080", "Cookie": f"_mw_sid={cookie}"},
            follow_redirects=False,
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(_submit, range(8)))

    assert statuses.count(303) == 1
    assert statuses.count(401) == 7


# ---------------------------------------------------------------------------
# 2-6. Rate limits, bypass via new sessions, and recovery
# ---------------------------------------------------------------------------


def test_repeated_failed_challenge_submissions_rate_limited_and_recovers() -> None:
    clock = [1000.0]
    with patch("pdp.app.routes.challenge.time.monotonic", side_effect=lambda: clock[0]):
        client = _make_client(challenge_session_fail_limit=3, challenge_rate_window_seconds=30)
        r_ch = client.get("/_mw/challenge?next=/login")
        assert r_ch.status_code == 200
        csrf = _extract_csrf(r_ch.text)

        # 3 failed attempts (missing human_confirm) -> 400
        for _ in range(3):
            r_fail = client.post(
                "/_mw/challenge/verify",
                data={"csrf_token": csrf, "next": "/login"},
                headers={"Origin": "http://localhost:8080"},
                follow_redirects=False,
            )
            assert r_fail.status_code == 400

        # 4th attempt -> 429 Too Many Requests with Retry-After
        r_429 = client.post(
            "/_mw/challenge/verify",
            data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
            headers={"Origin": "http://localhost:8080"},
            follow_redirects=False,
        )
        assert r_429.status_code == 429
        assert int(r_429.headers["retry-after"]) >= 1

        # Advance clock past 30s window -> legitimate retry succeeds
        clock[0] += 31.0
        r_ok = client.post(
            "/_mw/challenge/verify",
            data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
            headers={"Origin": "http://localhost:8080"},
            follow_redirects=False,
        )
        assert r_ok.status_code == 303


def test_challenge_get_session_flood_limited_and_recovers() -> None:
    clock = [2000.0]
    with patch("pdp.app.routes.challenge.time.monotonic", side_effect=lambda: clock[0]):
        client = _make_client(challenge_session_get_limit=4, challenge_rate_window_seconds=20)
        for _ in range(4):
            assert client.get("/_mw/challenge?next=/login").status_code == 200

        r_429 = client.get("/_mw/challenge?next=/login")
        assert r_429.status_code == 429
        assert int(r_429.headers["retry-after"]) >= 1

        clock[0] += 21.0
        assert client.get("/_mw/challenge?next=/login").status_code == 200


def test_new_session_creation_flood_and_dispatch_flood_limited() -> None:
    client = _make_client(
        challenge_global_new_session_limit=3,
        challenge_global_dispatch_limit=3,
        challenge_rate_window_seconds=60,
    )
    # Bypass attempt: fresh cookie-less requests to /_mw/challenge
    for _ in range(3):
        client.cookies.clear()
        assert client.get("/_mw/challenge?next=/login").status_code == 200

    client.cookies.clear()
    r_new_429 = client.get("/_mw/challenge?next=/login")
    assert r_new_429.status_code == 429
    assert int(r_new_429.headers["retry-after"]) >= 1

    # Dispatch flood
    for _ in range(3):
        assert client.get("/api/v1/challenge/dispatch?next=/login", follow_redirects=False).status_code == 302
    r_disp_429 = client.get("/api/v1/challenge/dispatch?next=/login", follow_redirects=False)
    assert r_disp_429.status_code == 429
    assert int(r_disp_429.headers["retry-after"]) >= 1


def test_session_expiry_during_challenge_completion_rejected() -> None:
    client = _make_client()
    store: InMemoryTTLSessionStore = client.app.state.container.store  # type: ignore[attr-defined]
    r_ch = client.get("/_mw/challenge?next=/login")
    csrf = _extract_csrf(r_ch.text)

    with store._lock:
        sid = next(iter(store._entries.keys()))
    store.delete(sid)

    r_sub = client.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
        headers={"Origin": "http://localhost:8080"},
        follow_redirects=False,
    )
    assert r_sub.status_code == 401
