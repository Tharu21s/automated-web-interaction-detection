"""Step 3.8 tests for S4 rolling-window GET cadence and preserved POST scoring."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from pdp.app.config import PDPSettings
from pdp.app.main import create_app
from pdp.app.risk.engine import RiskEvaluationInput, RuleBasedRiskEngine
from pdp.app.risk.features import CoarseTelemetrySummary
from pdp.app.store.memory_ttl import InMemoryTTLSessionStore


def _make_settings(**overrides: object) -> PDPSettings:
    defaults: dict[str, object] = {
        "hmac_secret": "test-secret-key-at-least-32-bytes-long-for-step3-8",
        "trusted_proxy_cidrs": ["127.0.0.1/32"],
        "cookie_secure": False,
    }
    defaults.update(overrides)
    return PDPSettings(**defaults)  # type: ignore[arg-type]


def _make_client(client_host: str = "127.0.0.1", **overrides: object) -> TestClient:
    app = create_app(_make_settings(**overrides))
    return TestClient(app, client=(client_host, 50000))


# ---------------------------------------------------------------------------
# Pure RiskEngine unit tests
# ---------------------------------------------------------------------------


def test_engine_get_five_rapid_requests_allowed() -> None:
    engine = RuleBasedRiskEngine()
    decision = engine.evaluate(
        RiskEvaluationInput(
            req_count=5,
            window_seconds=1.0,
            request_method="GET",
            get_rolling_count=5,
            get_rolling_window_seconds=1.0,
            summary=None,
        )
    )
    assert decision.decision == "ALLOW"
    assert decision.risk_score == 0.0
    assert decision.reason_codes == ("CLEAN_SESSION",)


def test_engine_get_six_requests_high_cadence_triggers_verify() -> None:
    engine = RuleBasedRiskEngine()
    decision = engine.evaluate(
        RiskEvaluationInput(
            req_count=6,
            window_seconds=1.0,
            request_method="GET",
            get_rolling_count=6,
            get_rolling_window_seconds=1.0,
            summary=None,
        )
    )
    assert decision.decision == "VERIFY"
    assert decision.risk_score == 0.45
    assert "ROLLING_GET_BURST_CADENCE" in decision.reason_codes
    assert "NO_BEHAVIOURAL_TELEMETRY" not in decision.reason_codes


def test_engine_get_eight_sustained_requests_in_window_triggers_verify() -> None:
    engine = RuleBasedRiskEngine()
    decision = engine.evaluate(
        RiskEvaluationInput(
            req_count=8,
            window_seconds=3.0,
            request_method="GET",
            get_rolling_count=8,
            get_rolling_window_seconds=3.0,
            summary=None,
        )
    )
    assert decision.decision == "VERIFY"
    assert decision.risk_score == 0.45
    assert "ROLLING_GET_BURST_CADENCE" in decision.reason_codes


def test_engine_get_slow_requests_allowed() -> None:
    engine = RuleBasedRiskEngine()
    decision = engine.evaluate(
        RiskEvaluationInput(
            req_count=10,
            window_seconds=10.0,
            request_method="GET",
            get_rolling_count=10,
            get_rolling_window_seconds=10.0,
            summary=None,
        )
    )
    assert decision.decision == "ALLOW"
    assert decision.risk_score == 0.0
    assert decision.reason_codes == ("CLEAN_SESSION",)


def test_engine_post_preserves_existing_scoring() -> None:
    engine = RuleBasedRiskEngine()
    decision = engine.evaluate(
        RiskEvaluationInput(
            req_count=3,
            window_seconds=1.0,
            request_method="POST",
            summary=None,
        )
    )
    assert decision.decision == "VERIFY"
    assert decision.risk_score == 0.55
    assert "HIGH_REQUEST_CADENCE" in decision.reason_codes
    assert "NO_BEHAVIOURAL_TELEMETRY" in decision.reason_codes


def test_engine_invalid_or_lowercase_method_defaults_to_strict_non_get() -> None:
    engine = RuleBasedRiskEngine()
    for method in ("", "HEAD", "get", "PUT"):
        decision = engine.evaluate(
            RiskEvaluationInput(
                req_count=3,
                window_seconds=1.0,
                request_method=method,
                summary=None,
            )
        )
        assert decision.decision == "VERIFY"
        assert "HIGH_REQUEST_CADENCE" in decision.reason_codes
        assert "NO_BEHAVIOURAL_TELEMETRY" in decision.reason_codes


def test_engine_accessibility_modalities_on_get_and_post() -> None:
    engine = RuleBasedRiskEngine()
    kbd_only = CoarseTelemetrySummary(
        vel_var=0.0,
        curv_ent=0.0,
        pause_ratio=0.1,
        scroll_cadence=0.0,
        key_int_var=0.0,
        evt_count=15,
        dwell_ms=4200,
    )
    scroll_only = CoarseTelemetrySummary(
        vel_var=0.0,
        curv_ent=0.0,
        pause_ratio=0.2,
        scroll_cadence=3.0,
        key_int_var=0.0,
        evt_count=12,
        dwell_ms=3500,
    )
    for summary in (kbd_only, scroll_only, None):
        d = engine.evaluate(
            RiskEvaluationInput(
                req_count=4,
                window_seconds=1.0,
                request_method="GET",
                get_rolling_count=4,
                get_rolling_window_seconds=1.0,
                summary=summary,
            )
        )
        assert d.decision == "ALLOW"
        assert d.risk_score == 0.0


# ---------------------------------------------------------------------------
# FastAPI /api/v1/evaluate integration tests
# ---------------------------------------------------------------------------


def test_evaluate_get_five_rapid_requests_allow_sixth_verify() -> None:
    client = _make_client()
    headers = {
        "X-Original-Method": "GET",
        "X-Client-IP": "203.0.113.10",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0",
    }
    for i in range(5):
        r = client.post("/api/v1/evaluate", headers=headers)
        assert r.status_code == 200, f"Request {i+1} failed: {r.text}"
        body = r.json()
        assert body["decision"] == "ALLOW", f"Expected ALLOW on GET #{i+1}, got {body}"

    r6 = client.post("/api/v1/evaluate", headers=headers)
    assert r6.status_code == 401
    body6 = r6.json()
    assert body6["decision"] == "VERIFY"
    assert "ROLLING_GET_BURST_CADENCE" in body6["reason_codes"]


def test_evaluate_get_expired_timestamps_outside_10s_window() -> None:
    clock = [1000.0]

    def fake_monotonic() -> float:
        return clock[0]

    with patch("pdp.app.store.memory_ttl.time.monotonic", side_effect=fake_monotonic), patch(
        "pdp.app.routes.evaluate.time.monotonic", side_effect=fake_monotonic
    ):
        client = _make_client()
        headers = {
            "X-Original-Method": "GET",
            "X-Client-IP": "203.0.113.11",
            "User-Agent": "Mozilla/5.0 Chrome/131.0.0.0",
        }
        # Burst 1: 5 GETs at t=1000.0
        for _ in range(5):
            r = client.post("/api/v1/evaluate", headers=headers)
            assert r.status_code == 200
            assert r.json()["decision"] == "ALLOW"

        # Advance 11 seconds so previous 5 GET timestamps expire (>10s window)
        clock[0] += 11.0

        # Burst 2: 5 more GETs at t=1011.0 -> total req_count=10, rolling_count=5 -> ALLOW
        for i in range(5):
            r = client.post("/api/v1/evaluate", headers=headers)
            assert r.status_code == 200
            assert r.json()["decision"] == "ALLOW", f"Burst 2 GET #{i+1} failed: {r.json()}"


def test_evaluate_untrusted_peer_cannot_spoof_get_method() -> None:
    # Trusted proxy is 127.0.0.1/32, so peer 198.51.100.5 is UNTRUSTED
    client = _make_client(client_host="198.51.100.5")
    headers = {
        "X-Original-Method": "GET",
        "User-Agent": "Mozilla/5.0 Chrome/131.0.0.0",
    }
    # 3 rapid requests: if spoofed GET worked, would be ALLOW; because untrusted, treated as POST -> VERIFY
    for _ in range(2):
        r = client.post("/api/v1/evaluate", headers=headers)
        assert r.status_code == 200
    r3 = client.post("/api/v1/evaluate", headers=headers)
    assert r3.status_code == 401
    body3 = r3.json()
    assert body3["decision"] == "VERIFY"
    assert "HIGH_REQUEST_CADENCE" in body3["reason_codes"]
    assert "NO_BEHAVIOURAL_TELEMETRY" in body3["reason_codes"]


def test_evaluate_missing_or_invalid_method_never_uses_get_policy() -> None:
    for bad_headers in (
        {"User-Agent": "Mozilla/5.0 Chrome/131.0.0.0"},
        {"X-Original-Method": "HEAD", "User-Agent": "Mozilla/5.0 Chrome/131.0.0.0"},
        {"X-Original-Method": "INVALID", "User-Agent": "Mozilla/5.0 Chrome/131.0.0.0"},
    ):
        c = _make_client()
        for _ in range(2):
            assert c.post("/api/v1/evaluate", headers=bad_headers).status_code == 200
        r3 = c.post("/api/v1/evaluate", headers=bad_headers)
        assert r3.status_code == 401
        assert r3.json()["decision"] == "VERIFY"
        assert "HIGH_REQUEST_CADENCE" in r3.json()["reason_codes"]


def test_evaluate_post_automation_preserved() -> None:
    client = _make_client()
    headers = {
        "X-Original-Method": "POST",
        "X-Client-IP": "203.0.113.12",
        "User-Agent": "python-httpx/0.28.1",
    }
    r1 = client.post("/api/v1/evaluate", headers=headers)
    assert r1.status_code == 401
    assert r1.json()["decision"] == "VERIFY"  # AUTOMATED_UA (0.50)
    assert client.post("/api/v1/evaluate", headers=headers).status_code == 401
    r3 = client.post("/api/v1/evaluate", headers=headers)
    assert r3.status_code == 403
    assert r3.json()["decision"] == "BLOCK"  # AUTOMATED_UA (0.50) + HIGH_REQUEST_CADENCE (0.35) + NO_BEHAVIOURAL_TELEMETRY (0.20)


def test_evaluate_get_timestamps_bounded_and_snapshot_isolated() -> None:
    client = _make_client()
    store: InMemoryTTLSessionStore = client.app.state.container.store  # type: ignore[attr-defined]
    headers = {
        "X-Original-Method": "GET",
        "X-Client-IP": "203.0.113.13",
        "User-Agent": "Mozilla/5.0 Chrome/131.0.0.0",
    }
    # Initialize session via /evaluate
    r0 = client.post("/api/v1/evaluate", headers=headers)
    assert r0.status_code == 200

    # Send 70 more GETs (total 71): first 4 return 200 (ALLOW), rest return 401 (VERIFY)
    for _ in range(70):
        r = client.post("/api/v1/evaluate", headers=headers)
        assert r.status_code in (200, 401)

    # Check store snapshot isolation and max_timestamps=64 bound
    with store._lock:
        assert len(store._entries) == 1
        sid = next(iter(store._entries.keys()))
    snap = store.get(sid)
    assert snap is not None
    assert snap.req_count == 71
    assert len(snap.get_req_timestamps) == 64

    # Mutating snapshot must not affect stored record
    snap.get_req_timestamps.clear()
    snap2 = store.get(sid)
    assert snap2 is not None
    assert len(snap2.get_req_timestamps) == 64


def test_evaluate_concurrent_get_requests_thread_safe() -> None:
    client = _make_client()
    r_init = client.post(
        "/_mw/api/v1/session/init",
        headers={"Origin": "http://localhost:8080", "User-Agent": "Mozilla/5.0 Chrome/131.0.0.0"},
    )
    assert r_init.status_code == 200

    def _do_get(_: int) -> int:
        res = client.post(
            "/api/v1/evaluate",
            headers={
                "X-Original-Method": "GET",
                "X-Client-IP": "203.0.113.14",
                "User-Agent": "Mozilla/5.0 Chrome/131.0.0.0",
            },
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(_do_get, range(12)))
    assert all(s in (200, 401) for s in statuses)


def test_evaluate_expired_session_resets_rolling_timestamps() -> None:
    client = _make_client(session_ttl_seconds=60)
    store: InMemoryTTLSessionStore = client.app.state.container.store  # type: ignore[attr-defined]
    headers = {
        "X-Original-Method": "GET",
        "X-Client-IP": "203.0.113.15",
        "User-Agent": "Mozilla/5.0 Chrome/131.0.0.0",
    }
    for _ in range(5):
        assert client.post("/api/v1/evaluate", headers=headers).json()["decision"] == "ALLOW"

    # Simulate session TTL expiry/eviction in the store
    with store._lock:
        old_sid = next(iter(store._entries.keys()))
    store.delete(old_sid)

    r_new = client.post("/api/v1/evaluate", headers=headers)
    assert r_new.status_code == 200
    assert r_new.json()["decision"] == "ALLOW"
    assert "set-cookie" in {k.lower() for k in r_new.headers.keys()}
    with store._lock:
        new_sid = next(iter(store._entries.keys()))
    assert new_sid != old_sid
    new_snap = store.get(new_sid)
    assert new_snap is not None
    assert new_snap.req_count == 1
    assert len(new_snap.get_req_timestamps) == 1
