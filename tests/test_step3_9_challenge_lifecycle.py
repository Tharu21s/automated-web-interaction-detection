"""Step 3.9 focused tests for challenge lifecycle, CR/LF sanitization, and verification expiry."""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from pdp.app.config import PDPSettings
from pdp.app.main import create_app
from pdp.app.risk.engine import RiskEvaluationInput, RuleBasedRiskEngine
from pdp.app.routes.challenge import sanitize_next_url
from pdp.app.store.memory_ttl import InMemoryTTLSessionStore


def _make_client(**overrides: object) -> TestClient:
    defaults: dict[str, object] = {
        "hmac_secret": "test-secret-key-at-least-32-bytes-long-for-step3-9",
        "trusted_proxy_cidrs": ["127.0.0.1/32"],
        "cookie_secure": False,
    }
    defaults.update(overrides)
    app = create_app(PDPSettings(**defaults))  # type: ignore[arg-type]
    return TestClient(app, client=("127.0.0.1", 50000))


def test_sanitize_next_url_rejects_crlf_and_control_chars() -> None:
    assert sanitize_next_url("/login") == "/login"
    assert sanitize_next_url("/?q=test") == "/?q=test"
    assert sanitize_next_url("/login\r\nSet-Cookie: evil=1") == "/"
    assert sanitize_next_url("/login\nX-Injected: 1") == "/"
    assert sanitize_next_url("/\t/evil.example") == "/"
    assert sanitize_next_url("/login\x00") == "/"
    assert sanitize_next_url("//evil.example") == "/"
    assert sanitize_next_url("https://evil.example") == "/"


def test_expired_verification_does_not_receive_discount() -> None:
    client = _make_client(session_ttl_seconds=60)
    store: InMemoryTTLSessionStore = client.app.state.container.store  # type: ignore[attr-defined]
    headers = {
        "X-Original-Method": "GET",
        "X-Client-IP": "203.0.113.20",
        "User-Agent": "python-httpx/0.28.1",
    }

    # 1. Suspicious request -> 401 VERIFY
    r_eval = client.post("/api/v1/evaluate", headers=headers)
    assert r_eval.status_code == 401

    # 2. Load and complete challenge -> rotated & verified
    r_ch = client.get("/_mw/challenge?next=/login&reason=verify")
    assert r_ch.status_code == 200
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', r_ch.text).group(1)  # type: ignore[union-attr]
    r_sub = client.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
        headers={"Origin": "http://localhost:8080"},
        follow_redirects=False,
    )
    assert r_sub.status_code == 303

    # 3. Verified session gets discount -> 200 ALLOW
    r_ver = client.post("/api/v1/evaluate", headers=headers)
    assert r_ver.status_code == 200
    assert "VERIFIED_DISCOUNT" in r_ver.json()["reason_codes"]

    # 4. Simulate session expiry/eviction -> old verified cookie no longer gets discount
    with store._lock:
        sid = next(iter(store._entries.keys()))
    store.delete(sid)

    r_exp = client.post("/api/v1/evaluate", headers=headers)
    assert r_exp.status_code == 401
    assert "VERIFIED_DISCOUNT" not in r_exp.json()["reason_codes"]


def test_verified_discount_does_not_override_trap_triggered() -> None:
    engine = RuleBasedRiskEngine()
    decision = engine.evaluate(
        RiskEvaluationInput(
            req_count=1,
            window_seconds=1.0,
            trap_triggered=True,
            verified=True,
        )
    )
    assert decision.decision == "BLOCK"
    assert "TRAP_TRIGGERED" in decision.reason_codes
    assert "VERIFIED_DISCOUNT" not in decision.reason_codes
