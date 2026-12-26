"""Step 3.7.1 Phase 6: Performance Isolation across c=1, 10, 50 (raw latencies persisted)."""

import asyncio
import json
import statistics
import subprocess
import time
from pathlib import Path
import httpx

OUT_DIR = Path(__file__).resolve().parent
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Cookie": ""}


def summarize(lat_ms: list[float], elapsed: float) -> dict:
    s = sorted(lat_ms)
    n = len(s)
    return {
        "n": n,
        "p50_ms": round(statistics.median(s), 3),
        "p95_ms": round(s[min(n - 1, max(0, int(0.95 * n) - 1))], 3),
        "p99_ms": round(s[min(n - 1, max(0, int(0.99 * n) - 1))], 3),
        "mean_ms": round(statistics.mean(s), 3),
        "rps": round(n / elapsed, 2) if elapsed > 0 else 0.0,
        "raw_latencies_ms": [round(x, 4) for x in lat_ms],
    }


async def bench_http(base_url: str, path: str, n: int, c: int) -> dict:
    sem = asyncio.Semaphore(c)
    limits = httpx.Limits(max_connections=c + 10, max_keepalive_connections=c)
    lat = []
    async with httpx.AsyncClient(base_url=base_url, timeout=10.0, limits=limits) as client:
        for _ in range(min(10, c * 2)):
            await client.get(path, headers=UA)
            client.cookies.clear()

        async def one():
            async with sem:
                t0 = time.perf_counter()
                r = await client.get(path, headers=UA)
                client.cookies.clear()
                lat.append((time.perf_counter() - t0) * 1000.0)
                assert r.status_code == 200

        t_start = time.perf_counter()
        await asyncio.gather(*[one() for _ in range(n)])
        elapsed = time.perf_counter() - t_start
    return summarize(lat, elapsed)


def bench_pdp_internal(n: int, c: int) -> dict:
    code = f"""
import concurrent.futures, json, statistics, time, urllib.request
def one(_):
    req = urllib.request.Request(
        "http://pdp-service:8000/api/v1/evaluate",
        data=b"",
        method="POST",
        headers={{"User-Agent": "Mozilla/5.0", "X-Client-IP": "1.2.3.4", "X-Original-URI": "/login", "X-Original-Method": "GET"}},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=10) as r:
        r.read()
    return (time.perf_counter() - t0) * 1000.0
t_start = time.perf_counter()
with concurrent.futures.ThreadPoolExecutor(max_workers={c}) as ex:
    lat = list(ex.map(one, range({n})))
elapsed = time.perf_counter() - t_start
s = sorted(lat)
n_len = len(s)
print(json.dumps({{
    "n": n_len,
    "p50_ms": round(statistics.median(s), 3),
    "p95_ms": round(s[min(n_len-1, max(0, int(0.95*n_len)-1))], 3),
    "p99_ms": round(s[min(n_len-1, max(0, int(0.99*n_len)-1))], 3),
    "mean_ms": round(statistics.mean(s), 3),
    "rps": round(n_len/elapsed, 2),
    "raw_latencies_ms": [round(x, 4) for x in lat],
}}))
"""
    out = subprocess.run(
        ["docker", "exec", "captcha-ssr-app", "python", "-c", code],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    return json.loads(out)


async def main():
    plan = [(1, 100), (10, 150), (50, 150)]
    results = []
    for c, n in plan:
        pdp = bench_pdp_internal(n, c)
        ssr = await bench_http("http://127.0.0.1:5000", "/login", n, c)
        ngx_bypass = await bench_http("http://127.0.0.1:8080", "/healthz", n, c)
        ngx_full = await bench_http("http://127.0.0.1:8080", "/login", n, c)
        results.append({
            "concurrency": c,
            "n": n,
            "direct_pdp_1w_internal": pdp,
            "direct_ssr_2w": ssr,
            "nginx_ssr_no_auth_no_subfilter_healthz": ngx_bypass,
            "nginx_pdp_subfilter_full_login": ngx_full,
        })

    (OUT_DIR / "perf_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    compact = [
        {
            "c": r["concurrency"],
            "n": r["n"],
            **{k: {kk: vv for kk, vv in v.items() if kk != "raw_latencies_ms"}
               for k, v in r.items() if isinstance(v, dict)},
        }
        for r in results
    ]
    print(json.dumps(compact, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
