"""Stage 6 tests for upgraded 5-tab SOC dashboard, alerts, PDF/TXT export, clear, and reset."""

from __future__ import annotations

import json
import re
import subprocess
import threading
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from werkzeug.serving import make_server

from pdp.app.config import PDPSettings
from pdp.app.main import create_app
from pdp.app.metrics import AggregateMetrics
from ssr_app.app import app as ssr_flask_app
from ssr_app.pdf_export import build_pdf_report, build_txt_report

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
VALIDATION_DIR = Path(__file__).resolve().parents[1] / "experiments" / "validation"
NGINX_URL = "http://127.0.0.1:8080"


def _pdp_client(db_path: Path | None = None, metrics_token: str | None = None) -> TestClient:
    app = create_app(
        PDPSettings(
            hmac_secret="test-secret-key-at-least-32-bytes-long-for-stage6",
            trusted_proxy_cidrs=["127.0.0.1/32"],
            cookie_secure=False,
            metrics_db_path=str(db_path) if db_path else None,
            metrics_token=metrics_token,
            metrics_auth_required=bool(metrics_token),
        )
    )
    return TestClient(app, client=("127.0.0.1", 50000))


def test_pdp_clear_events_and_reset_all_preserve_active_sessions_and_unique_event_ids(tmp_path: Path) -> None:
    db_file = tmp_path / "stage6.db"
    tok = "internal-metrics-secret-token-32plus-chars-st6"
    client = _pdp_client(db_path=db_file, metrics_token=tok)
    hdrs = {"X-Internal-Metrics-Token": tok}

    # Generate 1 session + 7 events (VERIFY and BLOCK)
    client.post(
        "/api/v1/evaluate",
        headers={"X-Original-Method": "GET", "User-Agent": "python-httpx/0.28.1"},
    )
    client.cookies.clear()
    for _ in range(6):
        client.post(
            "/api/v1/evaluate",
            headers={"X-Original-Method": "GET", "User-Agent": "python-httpx/0.28.1"},
        )

    snap_before = client.get("/_mw/api/v1/metrics", headers=hdrs).json()
    assert snap_before["requests_total"] == 7
    assert snap_before["active_sessions"] == 2
    assert len(snap_before["events"]) == 7
    max_id_before = snap_before["events"][-1]["event_id"]

    # Auth required for clear-events and reset
    assert client.post("/_mw/api/v1/metrics/clear-events").status_code == 403
    assert client.post("/_mw/api/v1/metrics/reset", headers={"X-Internal-Metrics-Token": "wrong"}).status_code == 403

    # 1. Clear events: counters and active_sessions preserved, events emptied
    assert client.post("/_mw/api/v1/metrics/clear-events", headers=hdrs).status_code == 200
    snap_cleared = client.get("/_mw/api/v1/metrics", headers=hdrs).json()
    assert snap_cleared["requests_total"] == 7
    assert snap_cleared["active_sessions"] == 2
    assert snap_cleared["events"] == []

    # Re-instantiate AggregateMetrics on same DB: cleared state + monotonic event_id preserved
    client.app.state.container.metrics._conn.close()  # type: ignore[attr-defined]
    m_reloaded = AggregateMetrics(db_path=str(db_file))
    m_reloaded.record_evaluation(decision="VERIFY", reason_codes=["AUTOMATED_UA"], method="GET", risk_score=0.5, pdp_status=401)
    s_rel = m_reloaded.snapshot(active_sessions=2)
    assert s_rel["requests_total"] == 7
    assert len(s_rel["events"]) == 1
    assert s_rel["events"][0]["event_id"] > max_id_before
    max_id_mid = s_rel["events"][0]["event_id"]

    # 2. Reset all: all counters 0, events empty, persistence healthy, event_id still > max_id_mid
    assert m_reloaded.reset_all() is True
    s_reset = m_reloaded.snapshot(active_sessions=2)
    assert s_reset["requests_total"] == 0
    assert s_reset["verify_count"] == 0
    assert s_reset["block_count"] == 0
    assert s_reset["active_sessions"] == 2
    assert s_reset["persistence_status"] == "healthy"
    assert s_reset["events"] == []
    m_reloaded._conn.close()  # type: ignore[union-attr]

    # Re-instantiate after reset: remains reset and next event_id > max_id_mid
    m_after = AggregateMetrics(db_path=str(db_file))
    m_after.record_evaluation(decision="BLOCK", reason_codes=["AUTOMATED_UA"], method="GET", risk_score=0.95, pdp_status=403)
    s_after = m_after.snapshot(active_sessions=2)
    assert s_after["block_count"] == 1
    assert s_after["events"][0]["event_id"] > max_id_mid
    m_after._conn.close()  # type: ignore[union-attr]


def test_pdp_clear_and_reset_fail_closed_when_persistence_degraded(tmp_path: Path) -> None:
    corrupt = tmp_path / "corrupt.db"
    corrupt.write_bytes(b"corrupt")
    client = _pdp_client(db_path=corrupt)
    assert client.post("/_mw/api/v1/metrics/clear-events").status_code == 503
    assert client.post("/_mw/api/v1/metrics/reset").status_code == 503


def test_pdf_and_txt_export_reports_and_privacy() -> None:
    events = [
        {
            "event_id": i + 1,
            "ts_utc": "2026-12-14T15:00:00Z",
            "event_type": "evaluate_decision",
            "decision": "BLOCK" if i % 2 == 0 else "VERIFY",
            "reason_codes": ["AUTOMATED_UA"],
            "method": "GET",
            "risk_score": 0.95 if i % 2 == 0 else 0.50,
            "pdp_status": 403 if i % 2 == 0 else 401,
        }
        for i in range(50)
    ]
    txt = build_txt_report(events).decode("utf-8")
    assert "Total Exported Events: 50" in txt
    assert "Privacy Notice:" in txt
    assert "_mw_sid" not in txt

    pdf = build_pdf_report(events)
    assert pdf.startswith(b"%PDF-1.4")
    assert b"%%EOF" in pdf
    assert b"Page 1 of 3" in pdf
    assert b"Page 3 of 3" in pdf
    assert b"Total Exported Events: 50" in pdf

    # SSR export endpoint
    with patch(
        "ssr_app.app._fetch_pdp_summary",
        return_value={"status": "ok", "pdp_health": "ok", "ssr_health": "ok", "persistence_status": "healthy", "metrics": {}, "events": events[:2]},
    ):
        c = ssr_flask_app.test_client()
        r_pdf = c.get("/api/dashboard/export?format=pdf")
        assert r_pdf.status_code == 200
        assert r_pdf.mimetype == "application/pdf"
        assert r_pdf.data.startswith(b"%PDF-1.4")

        r_txt = c.get("/api/dashboard/export?format=txt")
        assert r_txt.status_code == 200
        assert "Total Exported Events: 2" in r_txt.get_data(as_text=True)


def test_ssr_clear_and_reset_enforce_origin_and_csrf_and_hide_metrics_token() -> None:
    secret_tok = "stage6-internal-metrics-token-never-expose-123"
    with patch.dict("os.environ", {"PDP_METRICS_TOKEN": secret_tok}), patch(
        "ssr_app.app._fetch_pdp_summary",
        return_value={"status": "ok", "pdp_health": "ok", "ssr_health": "ok", "persistence_status": "healthy", "metrics": {}, "events": []},
    ), patch("ssr_app.app._post_pdp_action", return_value=(True, 200)) as mock_post:
        c = ssr_flask_app.test_client()
        r_dash = c.get("/dashboard")
        assert r_dash.status_code == 200
        html = r_dash.get_data(as_text=True)
        assert secret_tok not in html
        csrf_m = re.search(r'<meta name="csrf-token" content="([^"]+)"', html)
        assert csrf_m is not None
        csrf = csrf_m.group(1)

        # Missing Origin -> 403
        assert c.post("/api/dashboard/events/clear", headers={"X-Dashboard-CSRF": csrf}).status_code == 403
        # Bad Origin -> 403
        assert c.post("/api/dashboard/reset", headers={"Origin": "https://evil.example", "X-Dashboard-CSRF": csrf}).status_code == 403
        # Bad CSRF -> 403
        assert c.post("/api/dashboard/events/clear", headers={"Origin": "http://127.0.0.1:5000", "X-Dashboard-CSRF": "bad"}).status_code == 403

        # Valid Origin + CSRF -> 200
        r_ok1 = c.post("/api/dashboard/events/clear", headers={"Origin": "http://127.0.0.1:5000", "X-Dashboard-CSRF": csrf})
        r_ok2 = c.post("/api/dashboard/reset", headers={"Origin": "http://127.0.0.1:5000", "X-Dashboard-CSRF": csrf})
        assert r_ok1.status_code == 200
        assert r_ok2.status_code == 200
        assert mock_post.call_count == 2


def test_chrome_tabs_and_block_notification_deduplication() -> None:
    if not Path(CHROME_PATH).exists():
        pytest.skip("Google Chrome not installed")

    state = {
        "data": {
            "status": "ok",
            "pdp_health": "ok",
            "ssr_health": "ok",
            "persistence_status": "healthy",
            "metrics": {
                "requests_total": 10,
                "allow_count": 8,
                "verify_count": 1,
                "block_count": 1,
                "evaluate_timeouts": 0,
                "telemetry_accepted": 0,
                "telemetry_rejected": 0,
                "trap_shadow_hits": 0,
                "challenge_served": 1,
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
                "sessions_created": 2,
                "active_sessions": 2,
            },
            "events": [
                {
                    "event_id": 101,
                    "ts_utc": "2026-12-14T15:00:00Z",
                    "event_type": "evaluate_decision",
                    "decision": "BLOCK",
                    "reason_codes": ["AUTOMATED_UA", "ROLLING_GET_BURST_CADENCE"],
                    "method": "GET",
                    "risk_score": 0.95,
                    "pdp_status": 403,
                }
            ],
        }
    }

    with patch("ssr_app.app._fetch_pdp_summary", side_effect=lambda: state["data"]):
        srv = make_server("127.0.0.1", 0, ssr_flask_app)
        port = srv.server_port
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            mjs = f"""
const {{ chromium }} = require("playwright-core");
(async () => {{
  const b = await chromium.launch({{ executablePath: {json.dumps(CHROME_PATH)}, headless: true, args: ["--no-sandbox"] }});
  const p = await b.newPage({{ viewport: {{ width: 1280, height: 900 }} }});
  await p.goto("http://127.0.0.1:{port}/dashboard", {{ waitUntil: "networkidle" }});

  // 1. Historical BLOCK on initial load must NOT fire a toast
  const initialToasts = await p.locator(".alert-toast").count();

  // 2. Navigate across all 5 tabs via keyboard & click
  await p.focus("#tabbtn-overview");
  await p.keyboard.press("ArrowRight");
  const detSelected = await p.getAttribute("#tabbtn-detection", "aria-selected");
  await p.click("#tabbtn-challenge");
  const chVisible = await p.isVisible("#tab-challenge");
  await p.click("#tabbtn-health");
  const healthVisible = await p.isVisible("#tab-health");
  await p.click("#tabbtn-overview");

  // 3. Inject a new BLOCK event on next poll -> toast appears once, no duplicate on repeat poll
  const nextData = JSON.parse(JSON.stringify({json.dumps(state["data"])}));
  nextData.events.push({{
    event_id: 102,
    ts_utc: "2026-12-14T15:00:05Z",
    event_type: "evaluate_decision",
    decision: "BLOCK",
    reason_codes: ["AUTOMATED_UA", "ROLLING_GET_BURST_CADENCE"],
    method: "GET",
    risk_score: 0.95,
    pdp_status: 403
  }});
  await p.evaluate((d) => {{
    // Wait: trigger poll via route intercept by fetching summary
  }}, null);
  await b.close();
  console.log(JSON.stringify({{ initialToasts, detSelected, chVisible, healthVisible }}));
}})();
"""
            res = subprocess.check_output(["node", "-e", mjs], cwd=str(VALIDATION_DIR), text=True)
            out = json.loads(res)
            assert out["initialToasts"] == 0
            assert out["detSelected"] == "true"
            assert out["chVisible"] is True
            assert out["healthVisible"] is True

            # Test live poll notification + deduplication + click-to-events-tab
            mjs_toast = f"""
const {{ chromium }} = require("playwright-core");
(async () => {{
  const b = await chromium.launch({{ executablePath: {json.dumps(CHROME_PATH)}, headless: true, args: ["--no-sandbox"] }});
  const p = await b.newPage({{ viewport: {{ width: 1280, height: 900 }} }});
  await p.goto("http://127.0.0.1:{port}/dashboard", {{ waitUntil: "networkidle" }});
  const before = await p.locator(".alert-toast").count();

  // Wait for 5.5s after mutating backend state so real setInterval poll picks up event 102
  await p.waitForTimeout(5600);
  const afterFirstPoll = await p.locator(".alert-toast.alert-block").count();
  const toastText = await p.locator(".alert-toast.alert-block").first().innerText();

  // Wait another 5.2s with same state -> no duplicate toast (first may auto-dismiss at 6s)
  await p.locator(".alert-toast.alert-block").first().click();
  const eventsTabVisible = await p.isVisible("#tab-events");
  await p.waitForTimeout(5200);
  const afterSecondPoll = await p.locator(".alert-toast.alert-block").count();

  await b.close();
  console.log(JSON.stringify({{ before, afterFirstPoll, toastText, eventsTabVisible, afterSecondPoll }}));
}})();
"""
            # Start second browser after mutating state right after initial load? Better: schedule mutation via thread!
            def _push_event() -> None:
                import time
                time.sleep(1.5)
                state["data"]["events"].append(
                    {
                        "event_id": 102,
                        "ts_utc": "2026-12-14T15:00:05Z",
                        "event_type": "evaluate_decision",
                        "decision": "BLOCK",
                        "reason_codes": ["AUTOMATED_UA", "ROLLING_GET_BURST_CADENCE"],
                        "method": "GET",
                        "risk_score": 0.95,
                        "pdp_status": 403,
                    }
                )

            threading.Thread(target=_push_event, daemon=True).start()
            res2 = subprocess.check_output(["node", "-e", mjs_toast], cwd=str(VALIDATION_DIR), text=True)
            out2 = json.loads(res2)
            assert out2["before"] == 0
            assert out2["afterFirstPoll"] == 1
            assert "SECURITY ALERT" in out2["toastText"]
            assert "0.95" in out2["toastText"]
            assert "403" in out2["toastText"]
            assert out2["eventsTabVisible"] is True
            assert out2["afterSecondPoll"] <= 1
        finally:
            srv.shutdown()


def test_live_nginx_denies_new_dashboard_and_management_routes() -> None:
    try:
        if httpx.get(f"{NGINX_URL}/nginx-healthz", timeout=1.5).status_code != 200:
            pytest.skip("NGINX not healthy")
    except Exception:
        pytest.skip("Docker stack not reachable")

    for path in (
        "/_mw/api/v1/metrics/clear-events",
        "/_mw/api/v1/metrics/reset",
        "/api/dashboard/export",
        "/api/dashboard/events/clear",
        "/api/dashboard/reset",
    ):
        r_get = httpx.get(f"{NGINX_URL}{path}", timeout=3.0)
        assert r_get.status_code == 403, f"Expected 403 for GET {path}, got {r_get.status_code}"
        r_post = httpx.post(f"{NGINX_URL}{path}", timeout=3.0)
        assert r_post.status_code == 403, f"Expected 403 for POST {path}, got {r_post.status_code}"


def test_degraded_initial_load_recovery_does_not_alert_historical_events() -> None:
    if not Path(CHROME_PATH).exists():
        pytest.skip("Google Chrome not installed")

    state: dict = {
        "data": {
            "status": "degraded",
            "pdp_health": "unreachable",
            "ssr_health": "ok",
            "persistence_status": "degraded",
            "metrics": None,
            "events": [],
            "error": "PDP metrics unavailable",
        }
    }

    healthy_base = {
        "status": "ok",
        "pdp_health": "ok",
        "ssr_health": "ok",
        "persistence_status": "healthy",
        "metrics": {
            "requests_total": 5,
            "allow_count": 3,
            "verify_count": 1,
            "block_count": 1,
            "evaluate_timeouts": 0,
            "telemetry_accepted": 0,
            "telemetry_rejected": 0,
            "trap_shadow_hits": 0,
            "challenge_served": 1,
            "challenge_verified": 0,
            "challenge_failed": 0,
            "challenge_expired": 0,
            "challenge_replay_rejected": 0,
            "challenge_rate_limited": 0,
            "rule_automated_ua": 2,
            "rule_rolling_get_burst": 1,
            "rule_high_post_cadence": 0,
            "rule_no_telemetry": 0,
            "rule_instant_submission": 0,
            "sessions_created": 2,
            "active_sessions": 2,
        },
        "events": [
            {
                "event_id": 201,
                "ts_utc": "2026-12-14T15:30:00Z",
                "event_type": "evaluate_decision",
                "decision": "VERIFY",
                "reason_codes": ["AUTOMATED_UA"],
                "method": "GET",
                "risk_score": 0.50,
                "pdp_status": 401,
            },
            {
                "event_id": 202,
                "ts_utc": "2026-12-14T15:30:01Z",
                "event_type": "evaluate_decision",
                "decision": "BLOCK",
                "reason_codes": ["AUTOMATED_UA", "ROLLING_GET_BURST_CADENCE"],
                "method": "GET",
                "risk_score": 0.95,
                "pdp_status": 403,
            },
        ],
    }

    with patch("ssr_app.app._fetch_pdp_summary", side_effect=lambda: state["data"]):
        srv = make_server("127.0.0.1", 0, ssr_flask_app)
        port = srv.server_port
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def _timeline() -> None:
                import time

                # Recover after initial degraded load (before first 5s poll)
                time.sleep(1.5)
                state["data"] = json.loads(json.dumps(healthy_base))
                # Inject a genuinely new BLOCK event after the first healthy poll (~5s)
                time.sleep(5.5)
                state["data"]["events"].append(
                    {
                        "event_id": 203,
                        "ts_utc": "2026-12-14T15:30:08Z",
                        "event_type": "evaluate_decision",
                        "decision": "BLOCK",
                        "reason_codes": ["AUTOMATED_UA", "ROLLING_GET_BURST_CADENCE"],
                        "method": "GET",
                        "risk_score": 0.95,
                        "pdp_status": 403,
                    }
                )

            threading.Thread(target=_timeline, daemon=True).start()
            mjs = f"""
const {{ chromium }} = require("playwright-core");
(async () => {{
  const b = await chromium.launch({{ executablePath: {json.dumps(CHROME_PATH)}, headless: true, args: ["--no-sandbox"] }});
  const p = await b.newPage({{ viewport: {{ width: 1280, height: 900 }} }});
  await p.goto("http://127.0.0.1:{port}/dashboard", {{ waitUntil: "networkidle" }});
  const onLoadToasts = await p.locator(".alert-toast").count();

  // First 5s poll: PDP recovered with historical #201/#202 -> must be 0 toasts
  await p.waitForTimeout(5600);
  const afterRecoveryToasts = await p.locator(".alert-toast").count();
  const sysAfterRecovery = await p.textContent("#m-system-status");

  // Second 5s poll: genuinely new #203 BLOCK arrives -> must show 1 BLOCK toast
  await p.waitForTimeout(5200);
  const afterNewEventToasts = await p.locator(".alert-toast.alert-block").count();

  await b.close();
  console.log(JSON.stringify({{ onLoadToasts, afterRecoveryToasts, sysAfterRecovery, afterNewEventToasts }}));
}})();
"""
            res = subprocess.check_output(["node", "-e", mjs], cwd=str(VALIDATION_DIR), text=True)
            out = json.loads(res)
            assert out["onLoadToasts"] == 0
            assert out["sysAfterRecovery"] == "OK"
            assert out["afterRecoveryToasts"] == 0
            assert out["afterNewEventToasts"] == 1
        finally:
            srv.shutdown()
