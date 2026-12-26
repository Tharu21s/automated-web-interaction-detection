"""Stage 1 tests for dashboard metrics, event ring buffer, and internal metrics auth."""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from pdp.app.config import PDPSettings
from pdp.app.main import create_app
from pdp.app.metrics import EVENT_BUFFER_MAXLEN, AggregateMetrics
from pdp.app.security.csrf import mint_challenge_csrf
from pdp.app.security.tokens import mint_token


def _make_client(**overrides: object) -> TestClient:
    defaults: dict[str, object] = {
        "hmac_secret": "test-secret-key-at-least-32-bytes-long-for-stage1",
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


def test_metrics_auth_required_fails_closed_on_missing_or_weak_token() -> None:
    with pytest.raises(ValidationError):
        PDPSettings(
            hmac_secret="test-secret-key-at-least-32-bytes-long-for-stage1",
            metrics_auth_required=True,
            metrics_token=None,
        )
    with pytest.raises(ValidationError):
        PDPSettings(
            hmac_secret="test-secret-key-at-least-32-bytes-long-for-stage1",
            metrics_auth_required=True,
            metrics_token="short",
        )


def test_metrics_endpoint_authentication_missing_wrong_correct() -> None:
    tok = "internal-metrics-secret-token-32plus-chars-xy9"
    client = _make_client(metrics_auth_required=True, metrics_token=tok)

    assert client.get("/_mw/api/v1/metrics").status_code == 403
    assert client.get("/_mw/api/v1/metrics", headers={"X-Internal-Metrics-Token": "wrong"}).status_code == 403
    r_ok = client.get("/_mw/api/v1/metrics", headers={"X-Internal-Metrics-Token": tok})
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert tok not in str(body)
    assert "events" in body


def test_per_rule_counters_increment_only_on_contributing_rules() -> None:
    client = _make_client()

    # 1. Automated UA on GET -> rule_automated_ua=1, others=0
    r1 = client.post(
        "/api/v1/evaluate",
        headers={"X-Original-Method": "GET", "User-Agent": "python-httpx/0.28.1"},
    )
    assert r1.status_code == 401

    # 2. 6 rapid GETs with normal UA -> rule_rolling_get_burst=1
    c2 = _make_client()
    for _ in range(6):
        c2.post(
            "/api/v1/evaluate",
            headers={"X-Original-Method": "GET", "User-Agent": "Mozilla/5.0 Chrome/131.0.0.0"},
        )
    m2 = c2.get("/_mw/api/v1/metrics").json()
    assert m2["rule_rolling_get_burst"] == 1
    assert m2["rule_automated_ua"] == 0
    assert m2["rule_high_post_cadence"] == 0
    assert m2["rule_no_telemetry"] == 0

    # 3. 3 rapid POSTs without telemetry -> rule_high_post_cadence & rule_no_telemetry
    c3 = _make_client()
    for _ in range(3):
        c3.post(
            "/api/v1/evaluate",
            headers={"X-Original-Method": "POST", "User-Agent": "Mozilla/5.0 Chrome/131.0.0.0"},
        )
    m3 = c3.get("/_mw/api/v1/metrics").json()
    assert m3["rule_high_post_cadence"] >= 1
    assert m3["rule_no_telemetry"] == 1
    assert m3["rule_rolling_get_burst"] == 0


def test_mutually_exclusive_challenge_outcome_counters() -> None:
    secret = "test-secret-key-at-least-32-bytes-long-for-stage1"
    client = _make_client(hmac_secret=secret, challenge_session_fail_limit=2)

    # 1. Serve challenge -> challenge_served=1
    r_ch = client.get("/_mw/challenge?next=/login")
    assert r_ch.status_code == 200
    csrf = _extract_csrf(r_ch.text)

    # 2. Genuine failure (missing human_confirm) -> challenge_failed=1 (not expired/replay/rate_limited)
    r_fail = client.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf, "next": "/login"},
        headers={"Origin": "http://localhost:8080"},
        follow_redirects=False,
    )
    assert r_fail.status_code == 400

    # 3. Expired CSRF token -> challenge_expired=1 (does NOT increment challenge_failed)
    cookie_tok = client.cookies.get("_mw_sid") or ""
    from pdp.app.security.tokens import verify_token

    sid = verify_token(cookie_tok, secret).sid
    expired_csrf = mint_challenge_csrf(sid, secret, ttl_seconds=1, now=int(time.time()) - 10)
    r_exp = client.post(
        "/_mw/challenge/verify",
        data={"csrf_token": expired_csrf, "human_confirm": "1", "next": "/login"},
        headers={"Origin": "http://localhost:8080"},
        follow_redirects=False,
    )
    assert r_exp.status_code == 403

    # 4. 3rd submit hits failure rate limit -> challenge_rate_limited=1 (does NOT increment challenge_failed)
    r_429 = client.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
        headers={"Origin": "http://localhost:8080"},
        follow_redirects=False,
    )
    assert r_429.status_code == 429

    m = client.get("/_mw/api/v1/metrics").json()
    assert m["challenge_served"] == 1
    assert m["challenge_failed"] == 1
    assert m["challenge_expired"] == 1
    assert m["challenge_rate_limited"] == 1
    assert m["challenge_verified"] == 0
    assert m["challenge_replay_rejected"] == 0

    # 5. Pre-await race: store.get succeeds for both, then rotate_if_present returns None for the loser
    #    -> 1 challenge_verified, 1 challenge_replay_rejected, 0 challenge_failed
    c_conc = _make_client(hmac_secret=secret)
    r_c2 = c_conc.get("/_mw/challenge?next=/login")
    csrf2 = _extract_csrf(r_c2.text)
    tok2 = r_c2.cookies.get("_mw_sid") or ""

    orig_rotate = c_conc.app.state.container.store.rotate_if_present  # type: ignore[attr-defined]
    calls = {"n": 0}

    def _race_rotate(old_sid: str, new_sid: str, client_hash: str, *, verified: bool = False):
        calls["n"] += 1
        if calls["n"] == 1:
            return orig_rotate(old_sid, new_sid, client_hash, verified=verified)
        return None

    c_conc.app.state.container.store.rotate_if_present = _race_rotate  # type: ignore[attr-defined]
    r_win = c_conc.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf2, "human_confirm": "1", "next": "/login"},
        headers={"Origin": "http://localhost:8080", "Cookie": f"_mw_sid={tok2}"},
        follow_redirects=False,
    )
    assert r_win.status_code == 303

    # Simulate second in-flight request that passed store.get before rotation
    c_conc.app.state.container.store.get = lambda _sid: orig_rotate.__self__.create("dummy_unused", "h") if False else type("R", (), {"client_hash": "h", "challenge_fail_timestamps": []})()  # type: ignore[attr-defined]
    r_lose = c_conc.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf2, "human_confirm": "1", "next": "/login"},
        headers={"Origin": "http://localhost:8080", "Cookie": f"_mw_sid={tok2}"},
        follow_redirects=False,
    )
    assert r_lose.status_code == 401

    m_conc = c_conc.get("/_mw/api/v1/metrics").json()
    assert m_conc["challenge_verified"] == 1
    assert m_conc["challenge_replay_rejected"] == 1
    assert m_conc["challenge_failed"] == 0


def test_event_buffer_bounded_50_thread_safe_and_privacy_safe() -> None:
    metrics = AggregateMetrics()

    def _worker(i: int) -> None:
        metrics.record_evaluation(
            decision="VERIFY",
            reason_codes=["AUTOMATED_UA"],
            method="GET",
        )
        _ = metrics.snapshot(active_sessions=i)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_worker, range(120)))

    snap = metrics.snapshot(active_sessions=5)
    assert snap["verify_count"] == 120
    assert snap["rule_automated_ua"] == 120
    assert len(snap["events"]) == EVENT_BUFFER_MAXLEN == 50

    allowed_keys = {
        "event_id",
        "ts_utc",
        "event_type",
        "decision",
        "reason_codes",
        "method",
        "risk_score",
        "pdp_status",
    }
    for ev in snap["events"]:
        assert set(ev.keys()) == allowed_keys
        assert "sid" not in str(ev).lower()
        assert "127.0.0.1" not in str(ev)
        assert "python-httpx" not in str(ev)
