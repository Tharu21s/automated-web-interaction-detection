"""Read-only c=50 concurrency bottleneck diagnostic (Step 3.7 Phase 5)."""

import asyncio
import json
import statistics
import subprocess
import time
import httpx


def summarize(lat_ms: list[float]) -> dict:
    s = sorted(lat_ms)
    n = len(s)
    return {
        "n": n,
        "p50_ms": round(statistics.median(s), 3),
        "p95_ms": round(s[min(n - 1, max(0, int(0.95 * n) - 1))], 3),
        "p99_ms": round(s[min(n - 1, max(0, int(0.99 * n) - 1))], 3),
        "mean_ms": round(statistics.mean(s), 3),
    }


async def bench_host(url: str, n: int = 150, c: int = 50) -> dict:
    sem = asyncio.Semaphore(c)
    limits = httpx.Limits(max_connections=c + 10, max_keepalive_connections=c)
    lat = []
    async with httpx.AsyncClient(base_url=url, timeout=10.0, limits=limits) as client:
        for _ in range(10):
            await client.get("/login", headers={"User-Agent": "Mozilla/5.0", "Cookie": ""})
            client.cookies.clear()

        async def one():
            async with sem:
                t0 = time.perf_counter()
                r = await client.get("/login", headers={"User-Agent": "Mozilla/5.0", "Cookie": ""})
                client.cookies.clear()
                lat.append((time.perf_counter() - t0) * 1000.0)
                assert r.status_code == 200

        t_start = time.perf_counter()
        await asyncio.gather(*[one() for _ in range(n)])
        elapsed = time.perf_counter() - t_start
    res = summarize(lat)
    res["rps"] = round(n / elapsed, 2)
    return res


def bench_internal_pdp_evaluate(n: int = 150, c: int = 50) -> dict:
    code = f"""
import concurrent.futures, statistics, time, urllib.request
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
print(json.dumps({{
    "n": len(s),
    "p50_ms": round(statistics.median(s), 3),
    "p95_ms": round(s[int(0.95*len(s))-1], 3),
    "p99_ms": round(s[int(0.99*len(s))-1], 3),
    "mean_ms": round(statistics.mean(s), 3),
    "rps": round(len(s)/elapsed, 2),
}}))
"""
    out = subprocess.run(
        ["docker", "exec", "captcha-ssr-app", "python", "-c", "import json\n" + code],
        check=True, capture_output=True, text=True
    ).stdout.strip()
    return json.loads(out)


async def main():
    direct_ssr = await bench_host("http://127.0.0.1:5000", 150, 50)
    nginx_pep = await bench_host("http://127.0.0.1:8080", 150, 50)
    direct_pdp = bench_internal_pdp_evaluate(150, 50)
    print(json.dumps({
        "c50_direct_ssr_2workers": direct_ssr,
        "c50_direct_pdp_1worker_internal": direct_pdp,
        "c50_nginx_pep_end_to_end": nginx_pep,
    }, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
