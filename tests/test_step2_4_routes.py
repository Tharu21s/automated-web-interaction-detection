"""Focused integration tests for Milestone 2 Step 2.4 (FastAPI PDP routes)."""

import asyncio
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pdp.app.config import PDPSettings  # noqa: E402
from pdp.app.main import create_app  # noqa: E402
from pdp.app.risk.engine import RiskDecision, RiskEvaluationInput, RuleBasedRiskEngine  # noqa: E402
from pdp.app.security.tokens import mint_token  # noqa: E402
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


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _make_settings(**overrides) -> PDPSettings:
    defaults = {
        "hmac_secret": SECRET,
        "allowed_origins": ["http://127.0.0.1:8080"],
        "trusted_proxy_cidrs": ["127.0.0.1/32"],
        "evaluate_deadline_ms": 80,
        "max_concurrent_evaluations": 64,
    }
    defaults.update(overrides)
    return PDPSettings(**defaults)


def test_healthz_returns_ok_without_secrets():
    client = TestClient(create_app(settings=_make_settings()))
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "service": "pdp-service"}
    assert SECRET not in res.text


def test_session_init_api_and_browser_modes_and_csrf():
    client = TestClient(create_app(settings=_make_settings()))

    # 1. API client mode (no Origin/Referer)
    res_api = client.post("/_mw/api/v1/session/init")
    assert res_api.status_code == 200
    body_api = res_api.json()
    assert body_api["auth_channel"] == "api_header"
    assert body_api["session_token"]
    assert res_api.headers["X-Session-Token"] == body_api["session_token"]
    assert "set-cookie" not in res_api.headers

    # 2. Browser mode with invalid Origin -> 403
    res_bad_origin = client.post(
        "/_mw/api/v1/session/init",
        headers={"Origin": "https://evil.example"},
    )
    assert res_bad_origin.status_code == 403

    # 3. Browser mode with valid Origin -> sets HttpOnly cookie, no raw token in JSON
    res_browser = client.post(
        "/_mw/api/v1/session/init",
        headers={"Origin": "http://127.0.0.1:8080"},
    )
    assert res_browser.status_code == 200
    assert res_browser.json()["auth_channel"] == "browser_cookie"
    assert "session_token" not in res_browser.json()
    assert "HttpOnly" in res_browser.headers["set-cookie"]


def test_telemetry_validation_csrf_and_raw_data_rejection():
    client = TestClient(create_app(settings=_make_settings()))

    # Missing token -> 401
    assert client.post("/_mw/api/v1/telemetry", json=VALID_TELEMETRY).status_code == 401

    # Browser cookie mode without Origin/Referer -> 403 CSRF
    client.post("/_mw/api/v1/session/init", headers={"Origin": "http://127.0.0.1:8080"})
    res_no_origin = client.post("/_mw/api/v1/telemetry", json=VALID_TELEMETRY)
    assert res_no_origin.status_code == 403

    # Browser cookie mode with valid Origin -> 200
    res_ok = client.post(
        "/_mw/api/v1/telemetry",
        json=VALID_TELEMETRY,
        headers={"Origin": "http://127.0.0.1:8080"},
    )
    assert res_ok.status_code == 200
    assert res_ok.json() == {"status": "recorded"}

    # Raw coordinates / unknown fields rejected -> 422
    bad_payload = {
        "window_ms": 5000,
        "summary": {**VALID_TELEMETRY["summary"], "coords": [[10, 20, 1]]},
    }
    res_raw = client.post(
        "/_mw/api/v1/telemetry",
        json=bad_payload,
        headers={"Origin": "http://127.0.0.1:8080"},
    )
    assert res_raw.status_code == 422

    # Oversized payload rejected -> 413
    huge = {"window_ms": 5000, "pad": "x" * 5000}
    res_huge = client.post(
        "/_mw/api/v1/telemetry",
        json=huge,
        headers={"Origin": "http://127.0.0.1:8080"},
    )
    assert res_huge.status_code == 413


def test_session_expiration_rejected_on_telemetry_and_api_evaluate():
    clock = FakeClock()
    store = InMemoryTTLSessionStore(maxsize=100, ttl_seconds=60, timer=clock)
    client = TestClient(create_app(settings=_make_settings(session_ttl_seconds=60), store=store))

    init_res = client.post("/_mw/api/v1/session/init")
    tok = init_res.json()["session_token"]

    assert (
        client.post(
            "/_mw/api/v1/telemetry",
            json=VALID_TELEMETRY,
            headers={"X-Session-Token": tok},
        ).status_code
        == 200
    )

    clock.advance(61.0)
    assert (
        client.post(
            "/_mw/api/v1/telemetry",
            json=VALID_TELEMETRY,
            headers={"X-Session-Token": tok},
        ).status_code
        == 401
    )
    assert client.post("/api/v1/evaluate", headers={"X-Session-Token": tok}).status_code == 401


def test_evaluate_allow_verify_block_and_mixed_auth():
    client = TestClient(create_app(settings=_make_settings()))

    # 1. Clean browser bootstrap -> ALLOW (200)
    r_allow = client.post("/api/v1/evaluate", headers={"User-Agent": "Mozilla/5.0"})
    assert r_allow.status_code == 200
    assert r_allow.headers["X-Decision-Tier"] == "allow"
    assert r_allow.json()["decision"] == "ALLOW"
    assert "_mw_sid=" in r_allow.headers["set-cookie"]

    # 2. Mixed cookie + API header -> 400
    r_mixed = client.post("/api/v1/evaluate", headers={"X-Session-Token": "some-tok"})
    assert r_mixed.status_code == 400

    # 3. Automated UA on fresh API session -> VERIFY (401)
    client.cookies.clear()
    tok = client.post("/_mw/api/v1/session/init").json()["session_token"]
    r_verify = client.post(
        "/api/v1/evaluate",
        headers={"X-Session-Token": tok, "User-Agent": "python-httpx/0.28.1"},
    )
    assert r_verify.status_code == 401
    assert r_verify.headers["X-Decision-Tier"] == "verify"
    assert "AUTOMATED_UA" in r_verify.json()["reason_codes"]

    # 4. Burst cadence + Automated UA -> BLOCK (403, 0.50 + 0.35 = 0.85 >= 0.80)
    for _ in range(3):
        r_block = client.post(
            "/api/v1/evaluate",
            headers={"X-Session-Token": tok, "User-Agent": "python-httpx/0.28.1"},
        )
    assert r_block.status_code == 403
    assert r_block.headers["X-Decision-Tier"] == "block"
    assert r_block.json()["decision"] == "BLOCK"


def test_trusted_and_untrusted_proxy_ip_handling():
    store = InMemoryTTLSessionStore()
    # Trust NO proxies (127.0.0.1/32 excluded so TestClient peer 'testclient' is untrusted)
    app = create_app(
        settings=_make_settings(trusted_proxy_cidrs=["10.99.99.1/32"]),
        store=store,
    )
    client = TestClient(app)
    tok = client.post(
        "/_mw/api/v1/session/init",
        headers={"X-Client-IP": "203.0.113.99"},
    ).json()["session_token"]

    # Untrusted peer cannot influence client_hash via X-Client-IP
    tok_clean = client.post("/_mw/api/v1/session/init").json()["session_token"]
    from pdp.app.security.tokens import verify_token

    s1 = store.get(verify_token(tok, SECRET).sid)
    s2 = store.get(verify_token(tok_clean, SECRET).sid)
    assert s1 is not None and s2 is not None
    assert s1.client_hash == s2.client_hash


def test_aggregate_metrics_privacy():
    client = TestClient(create_app(settings=_make_settings()))
    tok = client.post("/_mw/api/v1/session/init").json()["session_token"]
    client.post("/_mw/api/v1/telemetry", json=VALID_TELEMETRY, headers={"X-Session-Token": tok})
    client.post("/api/v1/evaluate", headers={"X-Session-Token": tok, "User-Agent": "Mozilla/5.0"})

    m = client.get("/_mw/api/v1/metrics")
    assert m.status_code == 200
    data = m.json()
    assert data["requests_total"] == 1
    assert data["allow_count"] == 1
    assert data["telemetry_accepted"] == 1
    assert data["sessions_created"] == 1
    assert data["active_sessions"] == 1
    # Never expose session IDs, tokens, IPs, or behavioural values
    assert tok not in m.text
    for forbidden in ("sid", "client_hash", "vel_var", "curv_ent", "127.0.0.1"):
        assert forbidden not in data


class SlowRiskEngine(RuleBasedRiskEngine):
    def __init__(self, sleep_sec: float = 0.50) -> None:
        super().__init__()
        self.sleep_sec = sleep_sec
        self.active_threads = 0
        self.peak_threads = 0
        self._lock = __import__("threading").Lock()

    def evaluate(self, data: RiskEvaluationInput) -> RiskDecision:
        with self._lock:
            self.active_threads += 1
            self.peak_threads = max(self.peak_threads, self.active_threads)
        try:
            time.sleep(self.sleep_sec)
            return super().evaluate(data)
        finally:
            with self._lock:
                self.active_threads -= 1


@pytest.mark.anyio
async def test_repeated_evaluation_timeouts_and_concurrency_bounds():
    slow_engine = SlowRiskEngine(sleep_sec=0.50)
    app = create_app(
        settings=_make_settings(evaluate_deadline_ms=80, max_concurrent_evaluations=2),
        risk_engine=slow_engine,
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        # Measure individual request latency under a 500ms worker stall
        t_single = time.perf_counter()
        single_res = await ac.post("/api/v1/evaluate")
        single_ms = (time.perf_counter() - t_single) * 1000.0
        assert single_res.status_code == 200
        assert single_res.headers["X-Decision-Tier"] == "allow-timeout"
        assert single_ms < 150.0  # Returned promptly near 80ms, NOT 500ms

        # Fire 4 concurrent requests exceeding max_concurrent_evaluations=2
        t0 = time.perf_counter()
        responses = await asyncio.gather(*[ac.post("/api/v1/evaluate") for _ in range(4)])
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        for res in responses:
            assert res.status_code == 200
            assert res.headers["X-Decision-Tier"] == "allow-timeout"
            assert res.json()["reason_codes"] == ["EVALUATE_TIMEOUT_FAIL_OPEN"]

        assert elapsed_ms < 200.0
        assert slow_engine.peak_threads <= 2
        metrics = (await ac.get("/_mw/api/v1/metrics")).json()
        assert metrics["evaluate_timeouts"] == 5

        # Wait briefly so background sleeping threads exit cleanly before test teardown
        await asyncio.sleep(0.55)
        assert app.state.container.active_workers == 0


class FlakyRiskEngine(RuleBasedRiskEngine):
    def __init__(self) -> None:
        super().__init__()
        self.fail = True

    def evaluate(self, data: RiskEvaluationInput) -> RiskDecision:
        if self.fail:
            raise RuntimeError("unexpected scoring failure")
        return super().evaluate(data)


@pytest.mark.anyio
async def test_worker_slot_release_on_exception_submission_failure_and_recovery(monkeypatch):
    # 1. Worker exception releases slot and never leaks
    flaky = FlakyRiskEngine()
    app = create_app(
        settings=_make_settings(evaluate_deadline_ms=80, max_concurrent_evaluations=1),
        risk_engine=flaky,
    )
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        res_err = await ac.post("/api/v1/evaluate")
        assert res_err.status_code == 500
        assert app.state.container.active_workers == 0

        flaky.fail = False
        res_ok = await ac.post("/api/v1/evaluate", headers={"User-Agent": "Mozilla/5.0"})
        assert res_ok.status_code == 200
        assert res_ok.headers["X-Decision-Tier"] == "allow"
        assert app.state.container.active_workers == 0

    # 2. Thread submission failure before worker starts releases slot
    async def _fail_submit(*args, **kwargs):
        raise RuntimeError("threadpool unavailable")

    monkeypatch.setattr("anyio.to_thread.run_sync", _fail_submit)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        res_sub = await ac.post("/api/v1/evaluate")
        assert res_sub.status_code == 500
        assert app.state.container.active_workers == 0


@pytest.mark.anyio
async def test_saturation_recovery_after_stalled_workers_finish():
    class RecoverableSlowEngine(RuleBasedRiskEngine):
        def __init__(self) -> None:
            super().__init__()
            self.stall = True

        def evaluate(self, data: RiskEvaluationInput) -> RiskDecision:
            if self.stall:
                time.sleep(0.25)
            return super().evaluate(data)

    engine = RecoverableSlowEngine()
    app = create_app(
        settings=_make_settings(evaluate_deadline_ms=50, max_concurrent_evaluations=2),
        risk_engine=engine,
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        # Saturate both slots + trigger 3rd immediate fail-open
        res_batch = await asyncio.gather(*[ac.post("/api/v1/evaluate") for _ in range(3)])
        assert all(r.headers["X-Decision-Tier"] == "allow-timeout" for r in res_batch)
        assert app.state.container.active_workers <= 2

        # Wait for stalled workers to finish and verify full recovery
        await asyncio.sleep(0.30)
        assert app.state.container.active_workers == 0
        engine.stall = False
        recovered = await ac.post("/api/v1/evaluate", headers={"User-Agent": "Mozilla/5.0"})
        assert recovered.status_code == 200
        assert recovered.headers["X-Decision-Tier"] == "allow"
        assert app.state.container.active_workers == 0
