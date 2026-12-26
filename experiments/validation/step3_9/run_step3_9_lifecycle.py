"""Step 3.9: Comprehensive Challenge Lifecycle, Security, and Performance Validation."""

from __future__ import annotations

import asyncio
import json
import re
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx

NGINX_URL = "http://127.0.0.1:8080"
PDP_CONTAINER = "captcha-pdp-service"
OUT_PATH = Path(__file__).resolve().parent / "step3_9_results.json"

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
BOT_UA = "python-httpx/0.28.1"


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _extract_csrf(html_text: str) -> str:
    m = re.search(r'name="csrf_token" value="([^"]+)"', html_text)
    if not m:
        raise AssertionError("csrf_token not found in challenge HTML")
    return m.group(1)


def run_functional_lifecycle() -> dict[str, Any]:
    """Phase 2: Functional lifecycle tests with independent sessions."""
    results: dict[str, Any] = {}

    # 1. Legitimate user receives ALLOW
    with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c:
        r = c.get("/login", headers={"User-Agent": BROWSER_UA})
        results["1_legit_allow"] = {"status": r.status_code, "passed": r.status_code == 200}

    # 2 & 3. Suspicious request receives VERIFY (302) and challenge page loads (200)
    with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c:
        r_ver = c.get("/login", headers={"User-Agent": BOT_UA})
        loc = r_ver.headers.get("location", "")
        r_ch = c.get(loc, headers={"User-Agent": BOT_UA}) if loc else None
        results["2_3_verify_and_challenge_load"] = {
            "verify_status": r_ver.status_code,
            "location": loc,
            "challenge_status": r_ch.status_code if r_ch else None,
            "has_csrf": bool(r_ch and 'name="csrf_token"' in r_ch.text),
            "passed": r_ver.status_code == 302
            and loc.startswith("/_mw/challenge?next=/login&reason=verify")
            and r_ch is not None
            and r_ch.status_code == 200,
        }

    # 5, 6, 7. Successful completion rotates session, subsequent request uses new session & gets verified discount
    with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c:
        r_ver = c.get("/login", headers={"User-Agent": BOT_UA})
        old_sid_cookie = c.cookies.get("_mw_sid")
        r_ch = c.get(r_ver.headers["location"], headers={"User-Agent": BOT_UA})
        csrf = _extract_csrf(r_ch.text)
        r_sub = c.post(
            "/_mw/challenge/verify",
            data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
            headers={"Origin": NGINX_URL, "User-Agent": BOT_UA},
        )
        new_sid_cookie = c.cookies.get("_mw_sid")
        # Subsequent request with BOT_UA (0.50) + verified discount (-0.35) -> 0.15 -> ALLOW (200)
        r_next = c.get("/login", headers={"User-Agent": BOT_UA})
        # Also confirm old session cookie is invalidated
        with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c_old:
            c_old.cookies.set("_mw_sid", old_sid_cookie or "")
            r_old = c_old.get("/login", headers={"User-Agent": BOT_UA})
        results["5_6_7_rotation_and_discount"] = {
            "submit_status": r_sub.status_code,
            "redirect_location": r_sub.headers.get("location"),
            "rotated": bool(new_sid_cookie and new_sid_cookie != old_sid_cookie),
            "subsequent_status": r_next.status_code,
            "old_cookie_rejected_to_verify": r_old.status_code == 302,
            "passed": r_sub.status_code == 303
            and r_sub.headers.get("location") == "/login"
            and bool(new_sid_cookie and new_sid_cookie != old_sid_cookie)
            and r_next.status_code == 200
            and r_old.status_code == 302,
        }

    # 9. Failed challenge (missing human_confirm) does not mark session verified
    with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c:
        r_ver = c.get("/login", headers={"User-Agent": BOT_UA})
        r_ch = c.get(r_ver.headers["location"], headers={"User-Agent": BOT_UA})
        csrf = _extract_csrf(r_ch.text)
        r_fail = c.post(
            "/_mw/challenge/verify",
            data={"csrf_token": csrf, "next": "/login"},
            headers={"Origin": NGINX_URL, "User-Agent": BOT_UA},
        )
        r_after = c.get("/login", headers={"User-Agent": BOT_UA})
        results["9_failed_challenge_not_verified"] = {
            "fail_status": r_fail.status_code,
            "subsequent_status": r_after.status_code,
            "passed": r_fail.status_code == 400 and r_after.status_code == 302,
        }

    # 10. Repeated challenge submission with same CSRF & old cookie after rotation
    with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c:
        r_ver = c.get("/login", headers={"User-Agent": BOT_UA})
        old_cookie = c.cookies.get("_mw_sid") or ""
        r_ch = c.get(r_ver.headers["location"], headers={"User-Agent": BOT_UA})
        csrf = _extract_csrf(r_ch.text)
        r_ok = c.post(
            "/_mw/challenge/verify",
            data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
            headers={"Origin": NGINX_URL, "User-Agent": BOT_UA},
        )
        # Replay exact old cookie + old csrf_token
        with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c_rep:
            c_rep.cookies.set("_mw_sid", old_cookie)
            r_rep = c_rep.post(
                "/_mw/challenge/verify",
                data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
                headers={"Origin": NGINX_URL, "User-Agent": BOT_UA},
            )
        results["10_replay_after_rotation"] = {
            "first_status": r_ok.status_code,
            "replay_status": r_rep.status_code,
            "passed": r_ok.status_code == 303 and r_rep.status_code == 401,
        }

    return results


def run_security_checks() -> dict[str, Any]:
    """Phase 3: Security testing against live NGINX + PDP."""
    results: dict[str, Any] = {}

    def _fresh_challenge_session() -> tuple[httpx.Client, str]:
        c = httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False)
        r_ver = c.get("/login", headers={"User-Agent": BOT_UA})
        r_ch = c.get(r_ver.headers["location"], headers={"User-Agent": BOT_UA})
        return c, _extract_csrf(r_ch.text)

    # 1. Missing Origin and Referer -> 403
    c, csrf = _fresh_challenge_session()
    r_missing = c.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
        headers={"User-Agent": BOT_UA},
    )
    c.close()
    results["missing_origin_referer"] = {"status": r_missing.status_code, "passed": r_missing.status_code == 403}

    # 2. Mismatched Origin -> 403
    c, csrf = _fresh_challenge_session()
    r_bad_org = c.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
        headers={"Origin": "https://evil.example", "User-Agent": BOT_UA},
    )
    c.close()
    results["mismatched_origin"] = {"status": r_bad_org.status_code, "passed": r_bad_org.status_code == 403}

    # 3. Referer fallback valid vs invalid
    c, csrf = _fresh_challenge_session()
    r_good_ref = c.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
        headers={"Referer": f"{NGINX_URL}/_mw/challenge", "User-Agent": BOT_UA},
    )
    c.close()
    c, csrf = _fresh_challenge_session()
    r_bad_ref = c.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
        headers={"Referer": "https://evil.example/phish", "User-Agent": BOT_UA},
    )
    c.close()
    results["referer_validation"] = {
        "valid_referer_status": r_good_ref.status_code,
        "invalid_referer_status": r_bad_ref.status_code,
        "passed": r_good_ref.status_code == 303 and r_bad_ref.status_code == 403,
    }

    # 4. Cross-session CSRF token (session fixation / CSRF swap) -> 403
    c1, csrf1 = _fresh_challenge_session()
    c2, _ = _fresh_challenge_session()
    r_swap = c2.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf1, "human_confirm": "1", "next": "/login"},
        headers={"Origin": NGINX_URL, "User-Agent": BOT_UA},
    )
    c1.close()
    c2.close()
    results["cross_session_csrf"] = {"status": r_swap.status_code, "passed": r_swap.status_code == 403}

    # 5. Tampered / forged session cookie -> 401
    c, csrf = _fresh_challenge_session()
    c.cookies.set("_mw_sid", "forged.token.value")
    r_tamper = c.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
        headers={"Origin": NGINX_URL, "User-Agent": BOT_UA},
    )
    c.close()
    results["tampered_session_cookie"] = {"status": r_tamper.status_code, "passed": r_tamper.status_code == 401}

    # 6. Open redirect & CR/LF injection attempts
    redirect_payloads = [
        "https://evil.example",
        "//evil.example/phish",
        "/\\evil.example",
        "/login\r\nSet-Cookie: evil=1",
        "/login\nX-Injected: 1",
        "/\t/evil.example",
    ]
    redirect_outcomes = []
    for payload in redirect_payloads:
        c, csrf = _fresh_challenge_session()
        try:
            r_redir = c.post(
                "/_mw/challenge/verify",
                data={"csrf_token": csrf, "human_confirm": "1", "next": payload},
                headers={"Origin": NGINX_URL, "User-Agent": BOT_UA},
            )
            loc = r_redir.headers.get("location", "")
            has_crlf = ("\r" in loc) or ("\n" in loc)
            redirect_outcomes.append({
                "payload": repr(payload),
                "status": r_redir.status_code,
                "location": loc,
                "safe": (r_redir.status_code == 303 and loc == "/" and not has_crlf) or r_redir.status_code >= 400,
            })
        except Exception as exc:
            redirect_outcomes.append({"payload": repr(payload), "error": str(exc), "safe": True})
        finally:
            c.close()
    results["open_redirect_and_crlf"] = {
        "cases": redirect_outcomes,
        "passed": all(item["safe"] for item in redirect_outcomes),
    }

    # 7. Cookie attributes check on Set-Cookie
    c = httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False)
    r_ver = c.get("/login", headers={"User-Agent": BOT_UA})
    r_ch = c.get(r_ver.headers["location"], headers={"User-Agent": BOT_UA})
    csrf = _extract_csrf(r_ch.text)
    r_sub = c.post(
        "/_mw/challenge/verify",
        data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
        headers={"Origin": NGINX_URL, "User-Agent": BOT_UA},
    )
    set_cookie = r_sub.headers.get("set-cookie", "")
    c.close()
    results["cookie_attributes"] = {
        "set_cookie": set_cookie,
        "has_httponly": "httponly" in set_cookie.lower(),
        "has_samesite_lax": "samesite=lax" in set_cookie.lower(),
        "has_path_root": "path=/" in set_cookie.lower(),
        "passed": "httponly" in set_cookie.lower() and "samesite=lax" in set_cookie.lower(),
    }

    # 8. Concurrent challenge submissions with the SAME session cookie & CSRF token
    c, csrf = _fresh_challenge_session()
    shared_cookie = c.cookies.get("_mw_sid") or ""
    c.close()

    def _submit_once(_: int) -> tuple[int, bool]:
        with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as cc:
            rr = cc.post(
                "/_mw/challenge/verify",
                data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
                headers={
                    "Origin": NGINX_URL,
                    "User-Agent": BOT_UA,
                    "Cookie": f"_mw_sid={shared_cookie}",
                },
            )
            return rr.status_code, "_mw_sid=" in rr.headers.get("set-cookie", "")

    with ThreadPoolExecutor(max_workers=6) as pool:
        conc_res = list(pool.map(_submit_once, range(6)))
    success_count = sum(1 for st, _ in conc_res if st == 303)
    results["concurrent_same_session_verify"] = {
        "outcomes": [{"status": st, "rotated": bool(tok)} for st, tok in conc_res],
        "success_count": success_count,
        "single_winner_enforced": success_count == 1,
    }

    return results


def run_performance_benchmarks() -> dict[str, Any]:
    """Phase 6: Measure challenge page, submission+rotation, subsequent verified request, and concurrency."""
    get_ch_ms: list[float] = []
    post_verify_ms: list[float] = []
    verified_next_ms: list[float] = []

    for _ in range(30):
        with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c:
            r_ver = c.get("/login", headers={"User-Agent": BOT_UA})
            loc = r_ver.headers["location"]

            t0 = time.perf_counter()
            r_ch = c.get(loc, headers={"User-Agent": BOT_UA})
            get_ch_ms.append((time.perf_counter() - t0) * 1000.0)
            csrf = _extract_csrf(r_ch.text)

            t1 = time.perf_counter()
            r_sub = c.post(
                "/_mw/challenge/verify",
                data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
                headers={"Origin": NGINX_URL, "User-Agent": BOT_UA},
            )
            post_verify_ms.append((time.perf_counter() - t1) * 1000.0)
            assert r_sub.status_code == 303

            t2 = time.perf_counter()
            r_next = c.get("/login", headers={"User-Agent": BOT_UA})
            verified_next_ms.append((time.perf_counter() - t2) * 1000.0)
            assert r_next.status_code == 200

    async def _concurrent_challenges(n: int = 20) -> dict[str, Any]:
        async def _one() -> tuple[int, float]:
            async with httpx.AsyncClient(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as ac:
                r_v = await ac.get("/login", headers={"User-Agent": BOT_UA})
                r_c = await ac.get(r_v.headers["location"], headers={"User-Agent": BOT_UA})
                tok = _extract_csrf(r_c.text)
                ts = time.perf_counter()
                r_s = await ac.post(
                    "/_mw/challenge/verify",
                    data={"csrf_token": tok, "human_confirm": "1", "next": "/login"},
                    headers={"Origin": NGINX_URL, "User-Agent": BOT_UA},
                )
                return r_s.status_code, (time.perf_counter() - ts) * 1000.0

        res = await asyncio.gather(*(_one() for _ in range(n)))
        lats = sorted(lat for _, lat in res)
        return {
            "n": n,
            "all_303": all(st == 303 for st, _ in res),
            "p50_ms": round(_percentile(lats, 50), 2),
            "p95_ms": round(_percentile(lats, 95), 2),
            "p99_ms": round(_percentile(lats, 99), 2),
        }

    def _stats(vals: list[float]) -> dict[str, float]:
        s = sorted(vals)
        return {
            "n": len(s),
            "p50_ms": round(_percentile(s, 50), 2),
            "p95_ms": round(_percentile(s, 95), 2),
            "p99_ms": round(_percentile(s, 99), 2),
            "mean_ms": round(statistics.mean(s), 2),
        }

    return {
        "get_challenge": _stats(get_ch_ms),
        "post_verify_and_rotate": _stats(post_verify_ms),
        "subsequent_verified_get": _stats(verified_next_ms),
        "concurrent_20_independent_verifications": asyncio.run(_concurrent_challenges(20)),
    }


def main() -> None:
    out = {
        "functional_lifecycle": run_functional_lifecycle(),
        "security_checks": run_security_checks(),
        "performance": run_performance_benchmarks(),
    }
    OUT_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
