"""Step 3.5 tests: accessibility-safe shadow SSR honeypot injection & shadow trap reporting."""

import json
import subprocess
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from pdp.app.config import PDPSettings
from pdp.app.main import create_app

NGINX_URL = "http://127.0.0.1:8080"
BROWSER_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def _require_nginx():
    try:
        r = httpx.get(f"{NGINX_URL}/nginx-healthz", timeout=2.0)
        if r.status_code != 200:
            pytest.skip("NGINX not healthy")
    except httpx.HTTPError:
        pytest.skip("NGINX not running on 127.0.0.1:8080")


def test_collector_contains_shadow_hp_hook_without_forwarding_values():
    app = create_app(
        PDPSettings(
            hmac_secret="test-secret-key-with-at-least-32-chars-ok",
            trusted_proxy_cidrs=["127.0.0.1/32"],
        )
    )
    client = TestClient(app)
    res = client.get("/_mw/collector.js")
    assert res.status_code == 200
    body = res.text
    assert "_mw_hp_field" in body
    assert "/_mw/api/v1/trap/hp_field_shadow" in body
    # Never send hp.value in sendBeacon body
    assert 'sendBeacon(trapUrl, "")' in body


def test_nginx_injects_accessibility_safe_shadow_honeypot_on_ssr_forms():
    _require_nginx()
    for path in ["/login", "/contact", "/search?q=hub"]:
        r = httpx.get(f"{NGINX_URL}{path}", headers=BROWSER_UA, timeout=3.0)
        assert r.status_code == 200
        assert r.text.count('name="_mw_hp_field"') == 1
        assert 'form="_mw_none"' in r.text
        assert 'aria-hidden="true"' in r.text
        assert 'tabindex="-1"' in r.text
        assert 'autocomplete="off"' in r.text
        assert r.text.count('<script src="/_mw/collector.js" async></script>') == 1

    # Non-HTML /healthz and /_mw/collector.js must remain uninjected
    r_hz = httpx.get(f"{NGINX_URL}/healthz", timeout=3.0)
    assert "_mw_hp_field" not in r_hz.text
    r_js = httpx.get(f"{NGINX_URL}/_mw/collector.js", timeout=3.0)
    assert "aria-hidden" not in r_js.text


def test_shadow_trap_increments_metrics_without_auto_blocking():
    _require_nginx()

    def _get_metrics() -> dict:
        env_path = Path(__file__).resolve().parents[1] / "pdp" / ".env"
        metrics_tok = ""
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("PDP_METRICS_TOKEN="):
                metrics_tok = line.split("=", 1)[1].strip()
                break
        out = subprocess.run(
            [
                "docker",
                "exec",
                "-e",
                f"METRICS_TOK={metrics_tok}",
                "captcha-ssr-app",
                "python",
                "-c",
                "import os, urllib.request; req=urllib.request.Request('http://pdp-service:8000/_mw/api/v1/metrics', headers={'X-Internal-Metrics-Token': os.environ['METRICS_TOK']}); print(urllib.request.urlopen(req, timeout=3).read().decode())",
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        return json.loads(out)

    before = _get_metrics()
    with httpx.Client(base_url=NGINX_URL, timeout=5.0) as c:
        # Unauthenticated trap request must fail (401) without incrementing metrics
        r_unauth = httpx.post(f"{NGINX_URL}/_mw/api/v1/trap/hp_field_shadow", headers=BROWSER_UA, timeout=3.0)
        assert r_unauth.status_code == 401

        c.get("/login", headers=BROWSER_UA).raise_for_status()

        # Missing Origin/Referer -> 403
        assert c.post("/_mw/api/v1/trap/hp_field_shadow", headers=BROWSER_UA).status_code == 403
        assert c.get("/_mw/api/v1/trap/hp_field_shadow", headers=BROWSER_UA).status_code == 403
        # Cross-origin Origin -> 403 (GET and POST)
        assert (
            c.post(
                "/_mw/api/v1/trap/hp_field_shadow",
                headers={**BROWSER_UA, "Origin": "https://evil.example"},
            ).status_code
            == 403
        )
        assert (
            c.get(
                "/_mw/api/v1/trap/hp_field_shadow",
                headers={**BROWSER_UA, "Origin": "https://evil.example"},
            ).status_code
            == 403
        )
        # Cross-origin Referer -> 403
        assert (
            c.post(
                "/_mw/api/v1/trap/hp_field_shadow",
                headers={**BROWSER_UA, "Referer": "https://evil.example/page"},
            ).status_code
            == 403
        )

        # Ensure rejected requests did NOT increment trap_shadow_hits
        mid = _get_metrics()
        assert mid["trap_shadow_hits"] == before["trap_shadow_hits"]

        # Valid same-origin Origin -> 200
        r_trap = c.post(
            "/_mw/api/v1/trap/hp_field_shadow",
            headers={**BROWSER_UA, "Origin": NGINX_URL},
        )
        assert r_trap.status_code == 200
        assert r_trap.json() == {"status": "ok"}

        # Valid same-origin Referer fallback -> 200
        r_ref = c.get(
            "/_mw/api/v1/trap/decoy_ref_ok",
            headers={**BROWSER_UA, "Referer": f"{NGINX_URL}/login"},
        )
        assert r_ref.status_code == 200

        # Shadow mode: subsequent protected GET must still be allowed (not auto-blocked)
        r_after = c.get("/login", headers=BROWSER_UA)
        assert r_after.status_code == 200

    after = _get_metrics()
    assert after["trap_shadow_hits"] >= before["trap_shadow_hits"] + 2
    assert after["block_count"] == before["block_count"]


def test_trap_api_token_auth_and_invalid_token_rejected():
    app = create_app(
        PDPSettings(
            hmac_secret="test-secret-key-with-at-least-32-chars-ok",
            trusted_proxy_cidrs=["127.0.0.1/32"],
        )
    )
    client = TestClient(app)
    tok = client.post("/_mw/api/v1/session/init").json()["session_token"]

    assert client.post("/_mw/api/v1/trap/api_decoy", headers={"X-Session-Token": "tampered.tok"}).status_code == 401
    assert client.post("/_mw/api/v1/trap/api_decoy", headers={"X-Session-Token": tok}).status_code == 200
    assert client.get("/_mw/api/v1/metrics").json()["trap_shadow_hits"] == 1
