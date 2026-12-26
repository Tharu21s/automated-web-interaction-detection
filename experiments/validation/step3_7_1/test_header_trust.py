"""Step 3.7.1 Phase 5: Request-Method & Forwarding Header Trust Boundary Test."""

import json
import subprocess
import time
from pathlib import Path
import httpx

OUT_DIR = Path(__file__).resolve().parent
NGINX_URL = "http://127.0.0.1:8080"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def main():
    results = {}

    # 1. With PDP healthy: spoofed X-Original-Method / X-Original-URI / X-Client-IP
    r_get_spoof = httpx.get(
        f"{NGINX_URL}/login",
        headers={**UA, "X-Original-Method": "POST", "X-Original-URI": "/admin", "X-Client-IP": "9.9.9.9"},
        timeout=3.0,
    )
    r_post_spoof = httpx.post(
        f"{NGINX_URL}/login",
        data={"username": "u", "password": "p"},
        headers={**UA, "X-Original-Method": "GET", "X-Original-URI": "/healthz", "X-Client-IP": "9.9.9.9"},
        timeout=3.0,
    )
    results["pdp_healthy"] = {
        "get_login_with_spoofed_post_header": r_get_spoof.status_code,
        "post_login_with_spoofed_get_header": r_post_spoof.status_code,
    }

    # 2. With PDP stopped: prove NGINX uses actual $request_method, NOT spoofed X-Original-Method
    subprocess.run(["docker", "stop", "captcha-pdp-service"], check=True, capture_output=True)
    try:
        r_get_fail = httpx.get(
            f"{NGINX_URL}/login",
            headers={**UA, "X-Original-Method": "POST"},
            timeout=5.0,
        )
        r_post_fail = httpx.post(
            f"{NGINX_URL}/login",
            data={"username": "u", "password": "p"},
            headers={**UA, "X-Original-Method": "GET"},
            timeout=5.0,
        )
        results["pdp_stopped_spoof_resistance"] = {
            "get_login_spoofed_post_still_fails_open": r_get_fail.status_code,
            "post_login_spoofed_get_still_fails_closed_503": r_post_fail.status_code,
        }
    finally:
        subprocess.run(["docker", "start", "captcha-pdp-service"], check=True, capture_output=True)
        for _ in range(30):
            st = subprocess.run(
                ["docker", "inspect", "-f", "{{.State.Health.Status}}", "captcha-pdp-service"],
                capture_output=True, text=True,
            ).stdout.strip()
            if st == "healthy":
                break
            time.sleep(0.5)

    (OUT_DIR / "header_trust_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
