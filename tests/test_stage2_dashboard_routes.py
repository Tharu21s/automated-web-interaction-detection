"""Stage 2 tests for SSR dashboard routes, NGINX access denial, and Docker loopback binding."""

from __future__ import annotations

import io
import json
import urllib.error
from unittest.mock import patch

import httpx
import pytest

from ssr_app.app import app as ssr_flask_app

NGINX_URL = "http://127.0.0.1:8080"
SSR_LOCAL_URL = "http://127.0.0.1:5000"


def _require_docker_stack() -> None:
    try:
        r = httpx.get(f"{NGINX_URL}/nginx-healthz", timeout=1.5)
        if r.status_code != 200:
            pytest.skip("NGINX container not healthy")
    except Exception:
        pytest.skip("Docker stack not reachable on localhost:8080")


def _valid_pdp_payload() -> dict:
    return {
        "requests_total": 10,
        "allow_count": 7,
        "verify_count": 2,
        "block_count": 1,
        "evaluate_timeouts": 0,
        "telemetry_accepted": 3,
        "telemetry_rejected": 0,
        "trap_shadow_hits": 0,
        "challenge_served": 2,
        "challenge_verified": 1,
        "challenge_failed": 0,
        "challenge_expired": 0,
        "challenge_replay_rejected": 0,
        "challenge_rate_limited": 0,
        "rule_automated_ua": 2,
        "rule_rolling_get_burst": 1,
        "rule_high_post_cadence": 0,
        "rule_no_telemetry": 0,
        "rule_instant_submission": 0,
        "sessions_created": 4,
        "active_sessions": 2,
        "events": [
            {
                "ts_utc": "2026-12-14T13:00:00Z",
                "event_type": "evaluate_decision",
                "decision": "BLOCK",
                "reason_codes": ["AUTOMATED_UA", "ROLLING_GET_BURST_CADENCE"],
                "method": "GET",
            }
        ],
        "unexpected_extra_field": "should-be-dropped",
    }


class _FakeResp:
    def __init__(self, status: int, body: dict) -> None:
        self.status = status
        self._raw = json.dumps(body).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeResp":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_ssr_summary_validates_allowlist_and_hides_token() -> None:
    secret_tok = "super-secret-internal-metrics-token-123456"
    captured_headers: list[dict[str, str]] = []

    def _fake_urlopen(req, timeout=0.5):
        captured_headers.append(dict(req.header_items()))
        if req.full_url.endswith("/healthz"):
            return _FakeResp(200, {"status": "ok"})
        return _FakeResp(200, _valid_pdp_payload())

    with patch.dict("os.environ", {"PDP_METRICS_TOKEN": secret_tok}), patch(
        "ssr_app.app.urllib.request.urlopen", side_effect=_fake_urlopen
    ):
        client = ssr_flask_app.test_client()
        r_sum = client.get("/api/dashboard/summary")
        assert r_sum.status_code == 200
        data = r_sum.get_json()
        assert data["status"] == "ok"
        assert data["pdp_health"] == "ok"
        assert data["metrics"]["requests_total"] == 10
        assert "unexpected_extra_field" not in data["metrics"]
        assert len(data["events"]) == 1
        assert secret_tok not in r_sum.get_data(as_text=True)

        r_dash = client.get("/dashboard")
        assert r_dash.status_code == 200
        html_text = r_dash.get_data(as_text=True)
        assert "Adaptive CAPTCHA" in html_text
        assert secret_tok not in html_text

    # Confirm X-Internal-Metrics-Token was sent server-side
    assert any(h.get("X-internal-metrics-token") == secret_tok for h in captured_headers)


def test_ssr_summary_degrades_gracefully_on_timeout_unreachable_and_403() -> None:
    secret_tok = "super-secret-internal-metrics-token-123456"
    client = ssr_flask_app.test_client()

    # 1. Timeout / unreachable
    with patch.dict("os.environ", {"PDP_METRICS_TOKEN": secret_tok}), patch(
        "ssr_app.app.urllib.request.urlopen", side_effect=TimeoutError("timed out")
    ):
        r = client.get("/api/dashboard/summary")
        assert r.status_code == 200
        d = r.get_json()
        assert d["status"] == "degraded"
        assert d["pdp_health"] == "unreachable"
        assert d["metrics"] is None
        assert d["events"] == []
        assert secret_tok not in r.get_data(as_text=True)

    # 2. Auth failure (403)
    def _fake_403(req, timeout=0.5):
        if req.full_url.endswith("/healthz"):
            return _FakeResp(200, {"status": "ok"})
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b""))

    with patch.dict("os.environ", {"PDP_METRICS_TOKEN": secret_tok}), patch(
        "ssr_app.app.urllib.request.urlopen", side_effect=_fake_403
    ):
        r2 = client.get("/api/dashboard/summary")
        assert r2.status_code == 200
        d2 = r2.get_json()
        assert d2["status"] == "degraded"
        assert d2["metrics"] is None
        assert secret_tok not in r2.get_data(as_text=True)

    # 3. Invalid payload type (bool instead of int)
    bad = _valid_pdp_payload()
    bad["requests_total"] = True
    with patch("ssr_app.app.urllib.request.urlopen", return_value=_FakeResp(200, bad)):
        r3 = client.get("/api/dashboard/summary")
        assert r3.status_code == 200
        assert r3.get_json()["status"] == "degraded"


def test_live_nginx_denies_dashboard_and_local_dashboard_does_not_inflate_metrics() -> None:
    _require_docker_stack()

    # 1. Public NGINX :8080 denies /dashboard, /api/dashboard/summary, and /_mw/api/v1/metrics
    assert httpx.get(f"{NGINX_URL}/dashboard", timeout=3.0).status_code == 403
    assert httpx.get(f"{NGINX_URL}/api/dashboard/summary", timeout=3.0).status_code == 403
    assert httpx.get(f"{NGINX_URL}/_mw/api/v1/metrics", timeout=3.0).status_code == 403

    # 2. Local 127.0.0.1:5000 dashboard & summary work and do NOT increment requests_total or sessions_created
    r1 = httpx.get(f"{SSR_LOCAL_URL}/api/dashboard/summary", timeout=3.0)
    assert r1.status_code == 200
    s1 = r1.json()
    assert s1["status"] == "ok"
    req_before = s1["metrics"]["requests_total"]
    sess_before = s1["metrics"]["sessions_created"]

    r_dash = httpx.get(f"{SSR_LOCAL_URL}/dashboard", timeout=3.0)
    assert r_dash.status_code == 200
    assert "Adaptive CAPTCHA" in r_dash.text

    r2 = httpx.get(f"{SSR_LOCAL_URL}/api/dashboard/summary", timeout=3.0)
    assert r2.status_code == 200
    s2 = r2.json()
    assert s2["metrics"]["requests_total"] == req_before
    assert s2["metrics"]["sessions_created"] == sess_before
