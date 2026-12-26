"""Milestone 1 integration tests for unmodified SSR app and optional NGINX pass-through."""

import os
import sys
from pathlib import Path

import httpx
import pytest

SSR_DIR = Path(__file__).resolve().parent.parent / "ssr_app"
if str(SSR_DIR) not in sys.path:
    sys.path.insert(0, str(SSR_DIR))

from app import app as ssr_flask_app  # noqa: E402


@pytest.fixture
def ssr_client():
    ssr_flask_app.config["TESTING"] = True
    with ssr_flask_app.test_client() as client:
        yield client


def test_ssr_healthz(ssr_client):
    res = ssr_client.get("/healthz")
    assert res.status_code == 200
    assert res.get_json() == {"status": "ok", "service": "ssr-app"}


def test_ssr_routes_and_injection_markers(ssr_client):
    for path in ["/", "/login", "/search?q=mouse", "/contact"]:
        res = ssr_client.get(path)
        assert res.status_code == 200
        assert "text/html" in res.content_type
        body = res.get_data(as_text=True)
        assert "</body>" in body
        if path in ["/login", "/search?q=mouse", "/contact"]:
            assert "</form>" in body


def test_ssr_form_submissions(ssr_client):
    login_res = ssr_client.post("/login", data={"username": "alice", "password": "secret"})
    assert login_res.status_code == 200
    assert "Signed in as alice (demo)" in login_res.get_data(as_text=True)

    contact_res = ssr_client.post(
        "/contact", data={"name": "Bob", "email": "bob@example.com", "message": "Hello"}
    )
    assert contact_res.status_code == 200
    assert "Thank you, Bob" in contact_res.get_data(as_text=True)


def test_nginx_passthrough_if_running():
    """Verifies SSR route parity through NGINX (preserving Milestone 1 proxy-integrity goal)."""
    origin_url = os.environ.get("ORIGIN_URL", "http://127.0.0.1:5000")
    nginx_url = os.environ.get("NGINX_URL", "http://127.0.0.1:8080")

    try:
        health = httpx.get(f"{nginx_url}/nginx-healthz", timeout=1.0)
    except httpx.HTTPError:
        pytest.skip("NGINX is not running (Docker/NGINX unavailable on host).")

    assert health.status_code == 200
    browser_headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    injected_tag = '<script src="/_mw/collector.js" async></script>'
    injected_hp = (
        '<div aria-hidden="true" style="position:absolute;left:-9999px;top:-9999px;'
        'width:1px;height:1px;overflow:hidden;">'
        '<input type="text" name="_mw_hp_field" value="" tabindex="-1" autocomplete="off" form="_mw_none"></div>'
    )

    # 1. /healthz JSON must remain verbatim and uninjected
    direct_hz = httpx.get(f"{origin_url}/healthz", timeout=2.0)
    proxied_hz = httpx.get(f"{nginx_url}/healthz", timeout=2.0)
    assert proxied_hz.status_code == direct_hz.status_code == 200
    assert proxied_hz.text == direct_hz.text

    # 2. Protected SSR HTML routes must match direct origin modulo single collector & form honeypot injection
    for path in ["/", "/login", "/search?q=hub", "/contact"]:
        direct = httpx.get(f"{origin_url}{path}", timeout=2.0)
        proxied = httpx.get(f"{nginx_url}{path}", headers=browser_headers, timeout=2.0)
        assert proxied.status_code == direct.status_code == 200
        expected = direct.text
        if injected_hp in proxied.text:
            assert proxied.text.count(injected_hp) == expected.count("</form>")
            expected = expected.replace("</form>", f"{injected_hp}</form>")
        if injected_tag in proxied.text:
            assert proxied.text.count(injected_tag) == 1
            expected = expected.replace("</body>", f"{injected_tag}</body>", 1)
        assert proxied.text == expected
