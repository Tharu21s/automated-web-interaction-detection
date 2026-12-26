"""Step 3.9.1 live NGINX+PDP abuse and atomicity verification."""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx

NGINX_URL = "http://127.0.0.1:8080"
BOT_UA = "python-httpx/0.28.1"
OUT_PATH = Path(__file__).resolve().parent / "step3_9_1_live_results.json"


def _extract_csrf(html_text: str) -> str:
    m = re.search(r'name="csrf_token" value="([^"]+)"', html_text)
    assert m is not None
    return m.group(1)


def main() -> None:
    # 1. Concurrent same-session verification -> exactly 1x 303, 7x 401
    with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c:
        r_ver = c.get("/login", headers={"User-Agent": BOT_UA})
        r_ch = c.get(r_ver.headers["location"], headers={"User-Agent": BOT_UA})
        csrf = _extract_csrf(r_ch.text)
        cookie = c.cookies.get("_mw_sid") or ""

    def _submit(_: int) -> int:
        with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as cc:
            res = cc.post(
                "/_mw/challenge/verify",
                data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
                headers={"Origin": NGINX_URL, "User-Agent": BOT_UA, "Cookie": f"_mw_sid={cookie}"},
            )
            return res.status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        conc_statuses = list(pool.map(_submit, range(8)))

    # 2. Repeated failed challenge submissions -> 5x 400, 6th -> 429 + Retry-After
    fail_statuses: list[int] = []
    fail_retry_after: str | None = None
    with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c:
        r_ver = c.get("/login", headers={"User-Agent": BOT_UA})
        r_ch = c.get(r_ver.headers["location"], headers={"User-Agent": BOT_UA})
        csrf2 = _extract_csrf(r_ch.text)
        for _ in range(6):
            rf = c.post(
                "/_mw/challenge/verify",
                data={"csrf_token": csrf2, "next": "/login"},
                headers={"Origin": NGINX_URL, "User-Agent": BOT_UA},
            )
            fail_statuses.append(rf.status_code)
            if rf.status_code == 429:
                fail_retry_after = rf.headers.get("retry-after")

    # 3. Challenge GET flood within same session -> 10x 200, 11th -> 429 + Retry-After
    get_statuses: list[int] = []
    get_retry_after: str | None = None
    with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c:
        c.get("/login", headers={"User-Agent": BOT_UA})
        for _ in range(11):
            rg = c.get("/_mw/challenge?next=/login", headers={"User-Agent": BOT_UA})
            get_statuses.append(rg.status_code)
            if rg.status_code == 429:
                get_retry_after = rg.headers.get("retry-after")

    results: dict[str, Any] = {
        "concurrent_same_session_8": {
            "statuses": conc_statuses,
            "count_303": conc_statuses.count(303),
            "count_401": conc_statuses.count(401),
            "passed": conc_statuses.count(303) == 1 and conc_statuses.count(401) == 7,
        },
        "repeated_failed_submissions_6": {
            "statuses": fail_statuses,
            "retry_after": fail_retry_after,
            "passed": fail_statuses == [400, 400, 400, 400, 400, 429] and fail_retry_after is not None,
        },
        "session_challenge_get_flood_11": {
            "statuses": get_statuses,
            "retry_after": get_retry_after,
            "passed": get_statuses[:10] == [200] * 10 and get_statuses[10] == 429 and get_retry_after is not None,
        },
    }
    OUT_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
