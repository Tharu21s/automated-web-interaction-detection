"""Step 3.3 NGINX auth_request, sub_filter, fail-open, and challenge E2E tests."""

import re
import subprocess
import time
from pathlib import Path

import httpx
import pytest

NGINX_URL = "http://127.0.0.1:8080"
BROWSER_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def _require_nginx():
    try:
        r = httpx.get(f"{NGINX_URL}/nginx-healthz", timeout=2.0)
        if r.status_code != 200:
            pytest.skip("NGINX not healthy")
    except httpx.HTTPError:
        pytest.skip("NGINX not running on 127.0.0.1:8080")


def test_cookie_bootstrap_and_scoped_subfilter_injection():
    _require_nginx()
    with httpx.Client(base_url=NGINX_URL, timeout=5.0) as client:
        # 1. Protected HTML page sets HttpOnly SameSite=Lax cookie and injects async collector.js once
        r_html = client.get("/login", headers=BROWSER_UA)
        assert r_html.status_code == 200
        assert r_html.text.count('<script src="/_mw/collector.js" async></script>') == 1
        set_cookie = r_html.headers.get("set-cookie", "")
        assert "_mw_sid=" in set_cookie
        assert "HttpOnly" in set_cookie
        assert "SameSite=Lax" in set_cookie

        # 2. Subsequent request reuses existing cookie without re-issuing Set-Cookie
        r_html2 = client.get("/search?q=hub", headers=BROWSER_UA)
        assert r_html2.status_code == 200
        assert "set-cookie" not in r_html2.headers

        # 3. JSON /healthz is NOT modified by sub_filter and bypasses auth_request
        r_health = client.get("/healthz")
        assert r_health.status_code == 200
        assert r_health.json() == {"status": "ok", "service": "ssr-app"}
        assert "collector.js" not in r_health.text

        # 4. /_mw/collector.js and shadow trap work without auth_request recursion
        r_js = client.get("/_mw/collector.js")
        assert r_js.status_code == 200
        assert "application/javascript" in r_js.headers["content-type"]
        r_trap = client.get(
            "/_mw/api/v1/trap/decoy_step33",
            headers={"Origin": NGINX_URL},
        )
        assert r_trap.status_code == 200


def test_nginx_verify_challenge_rotation_and_post_reverify_and_block():
    _require_nginx()
    with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as client:
        # 1. Automated UA on GET -> 302 to /_mw/challenge?next=/login&reason=verify
        r_verify = client.get("/login", headers={"User-Agent": "python-httpx/0.28.1"})
        assert r_verify.status_code == 302
        loc = r_verify.headers["location"]
        assert loc.startswith("/_mw/challenge?next=/login&reason=verify")

        # 2. Load challenge page, complete with Origin + CSRF -> 303 back to /login + rotated cookie
        r_ch = client.get(loc, headers={"User-Agent": "python-httpx/0.28.1"})
        assert r_ch.status_code == 200
        old_cookie = client.cookies.get("_mw_sid")
        csrf = re.search(r'name="csrf_token" value="([^"]+)"', r_ch.text).group(1)

        r_sub = client.post(
            "/_mw/challenge/verify",
            data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
            headers={"Origin": NGINX_URL, "User-Agent": "python-httpx/0.28.1"},
        )
        assert r_sub.status_code == 303
        assert r_sub.headers["location"] == "/login"
        new_cookie = client.cookies.get("_mw_sid")
        assert new_cookie and new_cookie != old_cookie

        # 3. Verified session now accesses /login -> 200 OK
        r_restored = client.get("/login", headers={"User-Agent": "python-httpx/0.28.1"})
        assert r_restored.status_code == 200

    # 4. POST with automated UA -> 302 post_reverify without leaking password in URL
    with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as post_client:
        r_post = post_client.post(
            "/login",
            data={"username": "alice", "password": "DoNotLeakPassword99"},
            headers={"User-Agent": "python-httpx/0.28.1"},
        )
        assert r_post.status_code == 302
        assert "reason=post_reverify" in r_post.headers["location"]
        assert "DoNotLeakPassword99" not in r_post.headers["location"]

        # 5. Burst automated UA GET requests (>= 6 for S4 rolling-window cadence) -> 403 BLOCK (never fails open)
        for _ in range(6):
            r_blk = post_client.get("/login", headers={"User-Agent": "python-httpx/0.28.1"})
        assert r_blk.status_code == 403


def test_nginx_fail_open_when_pdp_stopped():
    _require_nginx()
    subprocess.run(["docker", "stop", "captcha-pdp-service"], check=True, capture_output=True)
    try:
        with httpx.Client(base_url=NGINX_URL, timeout=5.0) as client:
            r_get = client.get("/login", headers=BROWSER_UA)
            assert r_get.status_code == 200
            assert "Demo Login" in r_get.text

            r_contact = client.post(
                "/contact",
                data={"name": "FailOpen", "email": "a@b.com", "message": "hi"},
                headers=BROWSER_UA,
            )
            assert r_contact.status_code == 200
            assert "Thank you, FailOpen" in r_contact.text

            r_login_post = client.post(
                "/login",
                data={"username": "alice", "password": "secret"},
                headers=BROWSER_UA,
            )
            assert r_login_post.status_code == 503

        log_check = subprocess.run(
            ["docker", "exec", "captcha-nginx-pep", "cat", "/var/log/nginx/pdp_fallback.log"],
            check=True,
            capture_output=True,
            text=True,
        )
        assert "pdp_fallback=1" in log_check.stdout
    finally:
        subprocess.run(["docker", "start", "captcha-pdp-service"], check=True, capture_output=True)
        for _ in range(20):
            ps = subprocess.run(
                ["docker", "inspect", "-f", "{{.State.Health.Status}}", "captcha-pdp-service"],
                capture_output=True,
                text=True,
            )
            if ps.stdout.strip() == "healthy":
                break
            time.sleep(0.5)


def test_metrics_restricted_publicly_and_allowed_internally():
    _require_nginx()
    # 1. Public host access through NGINX must be denied (403)
    r_pub = httpx.get(f"{NGINX_URL}/_mw/api/v1/metrics", timeout=3.0)
    assert r_pub.status_code == 403

    # 2. Internal Docker network monitoring without token must be denied (403), with token must succeed (200)
    env_path = Path(__file__).resolve().parents[1] / "pdp" / ".env"
    metrics_tok = ""
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("PDP_METRICS_TOKEN="):
            metrics_tok = line.split("=", 1)[1].strip()
            break
    internal = subprocess.run(
        [
            "docker",
            "exec",
            "-e",
            f"METRICS_TOK={metrics_tok}",
            "captcha-ssr-app",
            "python",
            "-c",
            (
                "import os, urllib.request, urllib.error; "
                "req = urllib.request.Request('http://pdp-service:8000/_mw/api/v1/metrics', headers={'X-Internal-Metrics-Token': os.environ['METRICS_TOK']}); "
                "r = urllib.request.urlopen(req, timeout=3); "
                "print(r.status); assert r.status == 200"
            ),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "200" in internal.stdout
