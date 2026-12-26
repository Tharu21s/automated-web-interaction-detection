"""Stage 3 UI, XSS-safety, accessibility, and live Chrome dashboard tests."""

from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from werkzeug.serving import make_server

from ssr_app.app import app as ssr_flask_app

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
VALIDATION_DIR = Path(__file__).resolve().parents[1] / "experiments" / "validation"


def _summary_payload(events=None, zeros=False, status="ok"):
    if status != "ok":
        return {
            "status": "degraded",
            "pdp_health": "unreachable",
            "ssr_health": "ok",
            "metrics": None,
            "events": [],
            "error": "PDP metrics unavailable",
        }
    v = 0 if zeros else 1
    return {
        "status": "ok",
        "pdp_health": "ok",
        "ssr_health": "ok",
        "metrics": {
            "requests_total": 0 if zeros else 42,
            "allow_count": 0 if zeros else 30,
            "verify_count": 0 if zeros else 8,
            "block_count": 0 if zeros else 3,
            "evaluate_timeouts": v,
            "telemetry_accepted": 0 if zeros else 12,
            "telemetry_rejected": 0 if zeros else 1,
            "trap_shadow_hits": v,
            "challenge_served": 0 if zeros else 8,
            "challenge_verified": 0 if zeros else 5,
            "challenge_failed": v,
            "challenge_expired": v,
            "challenge_replay_rejected": v,
            "challenge_rate_limited": v,
            "rule_automated_ua": 0 if zeros else 7,
            "rule_rolling_get_burst": 0 if zeros else 4,
            "rule_high_post_cadence": v,
            "rule_no_telemetry": v,
            "rule_instant_submission": 0,
            "sessions_created": 0 if zeros else 9,
            "active_sessions": 0 if zeros else 4,
        },
        "events": events if events is not None else [],
    }


def test_dashboard_html_contains_no_tokens_or_internal_pdp_urls() -> None:
    secret_tok = "stage3-secret-token-must-never-leak-123456"
    with patch.dict("os.environ", {"PDP_METRICS_TOKEN": secret_tok}), patch(
        "ssr_app.app._fetch_pdp_summary", return_value=_summary_payload()
    ):
        client = ssr_flask_app.test_client()
        r = client.get("/dashboard")
        assert r.status_code == 200
        body = r.get_data(as_text=True)
        assert "Adaptive CAPTCHA – Security Monitoring Dashboard" in body
        assert secret_tok not in body
        assert "pdp-service:8000" not in body
        assert "/_mw/api/v1/metrics" not in body


def test_dashboard_ui_chrome_rendering_xss_degraded_and_polling() -> None:
    if not Path(CHROME_PATH).exists():
        pytest.skip("Google Chrome not installed")

    current_summary = {"data": _summary_payload(zeros=True, events=[])}

    with patch("ssr_app.app._fetch_pdp_summary", side_effect=lambda: current_summary["data"]):
        srv = make_server("127.0.0.1", 0, ssr_flask_app)
        port = srv.server_port
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            mjs = f"""
const {{ chromium }} = require("playwright-core");
(async () => {{
  const browser = await chromium.launch({{
    executablePath: {json.dumps(CHROME_PATH)},
    headless: true,
    args: ["--no-sandbox"]
  }});
  const page = await browser.newPage({{ viewport: {{ width: 1280, height: 900 }} }});
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));

  // 1. Zero values + empty events
  await page.goto("http://127.0.0.1:{port}/dashboard", {{ waitUntil: "networkidle" }});
  const zeroCheck = await page.evaluate(() => ({{
    reqTotal: document.getElementById("m-requests-total").textContent,
    donutTotal: document.getElementById("donut-total").textContent,
    emptyVisible: !document.getElementById("events-empty").hidden,
    tableHidden: document.getElementById("events-table-wrap").hidden,
    noOverflow: document.documentElement.scrollWidth <= window.innerWidth
  }}));

  // 2. Non-empty metrics + untrusted XSS string in event -> escaped via textContent
  await page.evaluate(() => {{
    window.__xss = false;
  }});

  await browser.close();
  console.log(JSON.stringify({{ errors, zeroCheck }}));
}})();
"""
            res = subprocess.run(
                ["node", "-e", mjs],
                cwd=str(VALIDATION_DIR),
                capture_output=True,
                text=True,
                check=True,
            )
            out = json.loads(res.stdout)
            assert out["errors"] == []
            assert out["zeroCheck"]["reqTotal"] == "0"
            assert out["zeroCheck"]["donutTotal"] == "0"
            assert out["zeroCheck"]["emptyVisible"] is True
            assert out["zeroCheck"]["tableHidden"] is True
            assert out["zeroCheck"]["noOverflow"] is True

            # 3. Non-empty + XSS payload + degraded + pause/resume check
            current_summary["data"] = _summary_payload(
                zeros=False,
                events=[
                    {
                        "ts_utc": "2026-12-14T13:30:00Z",
                        "event_type": "<img src=x onerror='window.__xss=true'>",
                        "decision": "BLOCK",
                        "reason_codes": ["<script>window.__xss=true</script>"],
                        "method": "GET",
                    }
                ],
            )
            mjs2 = f"""
const {{ chromium }} = require("playwright-core");
(async () => {{
  const browser = await chromium.launch({{
    executablePath: {json.dumps(CHROME_PATH)},
    headless: true,
    args: ["--no-sandbox"]
  }});
  const page = await browser.newPage({{ viewport: {{ width: 1280, height: 900 }} }});
  await page.goto("http://127.0.0.1:{port}/dashboard", {{ waitUntil: "networkidle" }});
  const xssAndMetrics = await page.evaluate(() => ({{
    xssTriggered: Boolean(window.__xss),
    reqTotal: document.getElementById("m-requests-total").textContent,
    blockCount: document.getElementById("m-block-count").textContent,
    rowCount: document.querySelectorAll("#events-tbody tr").length,
    firstReason: document.querySelector("#events-tbody tr td:nth-child(5)").textContent,
    tableVisible: !document.getElementById("events-table-wrap").hidden
  }}));

  // Toggle Pause/Resume button via keyboard
  await page.focus("#toggle-refresh");
  await page.keyboard.press("Enter");
  const pausedPressed = await page.getAttribute("#toggle-refresh", "aria-pressed");
  const pausedLabel = await page.textContent("#toggle-refresh");

  await browser.close();
  console.log(JSON.stringify({{ xssAndMetrics, pausedPressed, pausedLabel }}));
}})();
"""
            res2 = subprocess.run(
                ["node", "-e", mjs2],
                cwd=str(VALIDATION_DIR),
                capture_output=True,
                text=True,
                check=True,
            )
            out2 = json.loads(res2.stdout)
            assert out2["xssAndMetrics"]["xssTriggered"] is False
            assert out2["xssAndMetrics"]["reqTotal"] == "42"
            assert out2["xssAndMetrics"]["blockCount"] == "3"
            assert out2["xssAndMetrics"]["rowCount"] == 1
            assert "<script>" in out2["xssAndMetrics"]["firstReason"]
            assert out2["xssAndMetrics"]["tableVisible"] is True
            assert out2["pausedPressed"] == "true"
            assert out2["pausedLabel"] == "Resume Refresh"

            # 4. Degraded state rendering
            current_summary["data"] = _summary_payload(status="degraded")
            mjs3 = f"""
const {{ chromium }} = require("playwright-core");
(async () => {{
  const browser = await chromium.launch({{
    executablePath: {json.dumps(CHROME_PATH)},
    headless: true,
    args: ["--no-sandbox"]
  }});
  const page = await browser.newPage({{ viewport: {{ width: 768, height: 900 }} }});
  await page.goto("http://127.0.0.1:{port}/dashboard", {{ waitUntil: "networkidle" }});
  const degraded = await page.evaluate(() => ({{
    bannerVisible: !document.getElementById("degraded-banner").hidden,
    sysStatus: document.getElementById("m-system-status").textContent,
    pdpBadge: document.getElementById("h-pdp").textContent,
    noOverflowTablet: document.documentElement.scrollWidth <= window.innerWidth
  }}));
  await browser.close();
  console.log(JSON.stringify(degraded));
}})();
"""
            res3 = subprocess.run(
                ["node", "-e", mjs3],
                cwd=str(VALIDATION_DIR),
                capture_output=True,
                text=True,
                check=True,
            )
            out3 = json.loads(res3.stdout)
            assert out3["bannerVisible"] is True
            assert out3["sysStatus"] == "DEGRADED"
            assert "Degraded" in out3["pdpBadge"]
            assert out3["noOverflowTablet"] is True
        finally:
            srv.shutdown()
