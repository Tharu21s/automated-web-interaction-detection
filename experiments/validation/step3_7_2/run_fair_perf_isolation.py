"""Step 3.7.2 Phase 5: 5-Stage Fair Performance Isolation (c=1, 10, 50; 2 repeated runs).

Isolates:
1. Direct SSR (127.0.0.1:5000/login)
2. NGINX -> SSR without PDP auth (ephemeral nginx on :18096 -> ssr-app:5000/login)
3. PDP evaluation independently (http://pdp-service:8000/api/v1/evaluate inside Docker)
4. NGINX auth_request with PDP only (ephemeral nginx on :18097 -> pdp-service:8000, no SSR)
5. Full NGINX + PDP + SSR pipeline (127.0.0.1:8080/login)

Persists all raw_latencies_ms to experiments/validation/step3_7_2/fair_perf_results.json.
"""

import asyncio
import json
import statistics
import subprocess
import time
from pathlib import Path
import httpx

OUT_DIR = Path(__file__).resolve().parent
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Cookie": ""}
DOCKER_NET = "captcha_captcha_net"

NGINX_SSR_ONLY_CONF = """worker_processes auto;
events { worker_connections 1024; }
http {
    upstream ssr_origin { server ssr-app:5000; keepalive 16; }
    server {
        listen 80;
        location / {
            proxy_pass http://ssr_origin;
            proxy_http_version 1.1;
            proxy_set_header Connection "";
            proxy_set_header Host $host;
        }
    }
}
"""

NGINX_AUTH_ONLY_CONF = """worker_processes auto;
events { worker_connections 1024; }
http {
    upstream pdp_backend { server pdp-service:8000; keepalive 16; }
    server {
        listen 80;
        location = /_pdp_evaluate {
            internal;
            proxy_pass http://pdp_backend/api/v1/evaluate;
            proxy_http_version 1.1;
            proxy_set_header Connection "";
            proxy_method POST;
            proxy_pass_request_body off;
            proxy_set_header Content-Length "";
            proxy_set_header X-Original-URI $request_uri;
            proxy_set_header X-Original-Method $request_method;
            proxy_set_header X-Client-IP $remote_addr;
            proxy_set_header Host $host;
            proxy_next_upstream off;
            proxy_connect_timeout 15ms;
            proxy_send_timeout 15ms;
            proxy_read_timeout 90ms;
        }
        location = /ok { return 200 "ok\\n"; }
        location / {
            auth_request /_pdp_evaluate;
            try_files /nonexistent @ok;
        }
        location @ok { return 200 "ok\\n"; }
    }
}
"""


def summarize(lat_ms: list[float], elapsed: float, errors: int) -> dict:
    s = sorted(lat_ms)
    n = len(s)
    return {
        "n": n,
        "errors": errors,
        "p50_ms": round(statistics.median(s), 3) if n else 0.0,
        "p95_ms": round(s[min(n - 1, max(0, int(0.95 * n) - 1))], 3) if n else 0.0,
        "p99_ms": round(s[min(n - 1, max(0, int(0.99 * n) - 1))], 3) if n else 0.0,
        "mean_ms": round(statistics.mean(s), 3) if n else 0.0,
        "rps": round(n / elapsed, 2) if elapsed > 0 else 0.0,
        "raw_latencies_ms": [round(x, 4) for x in lat_ms],
    }


async def bench_http(base_url: str, path: str, n: int, c: int) -> dict:
    sem = asyncio.Semaphore(c)
    limits = httpx.Limits(max_connections=c + 10, max_keepalive_connections=c)
    lat = []
    errors = 0
    async with httpx.AsyncClient(base_url=base_url, timeout=10.0, limits=limits) as client:
        for _ in range(min(10, c * 2)):
            await client.get(path, headers=UA)
            client.cookies.clear()

        async def one():
            nonlocal errors
            async with sem:
                t0 = time.perf_counter()
                try:
                    r = await client.get(path, headers=UA)
                    client.cookies.clear()
                    lat.append((time.perf_counter() - t0) * 1000.0)
                    if r.status_code != 200:
                        errors += 1
                except httpx.HTTPError:
                    errors += 1

        t_start = time.perf_counter()
        await asyncio.gather(*[one() for _ in range(n)])
        elapsed = time.perf_counter() - t_start
    return summarize(lat, elapsed, errors)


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
with concurrent.futures.ThreadPoolExecutor(max_workers=min(10, {c})) as ex:
    list(ex.map(one, range(min(10, {c}*2))))
t_start = time.perf_counter()
with concurrent.futures.ThreadPoolExecutor(max_workers={c}) as ex:
    lat = list(ex.map(one, range({n})))
elapsed = time.perf_counter() - t_start
s = sorted(lat)
n_len = len(s)
print(json.dumps({{
    "n": n_len,
    "errors": 0,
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
    c1_conf = OUT_DIR / "nginx_ssr_only.conf"
    c2_conf = OUT_DIR / "nginx_auth_only.conf"
    c1_conf.write_text(NGINX_SSR_ONLY_CONF, encoding="utf-8")
    c2_conf.write_text(NGINX_AUTH_ONLY_CONF, encoding="utf-8")

    try:
        subprocess.run(
            ["docker", "run", "-d", "--rm", "--network", DOCKER_NET, "--name", "iso_ngx_ssr", "-p", "18096:80", "-v", f"{c1_conf}:/etc/nginx/nginx.conf:ro", "nginx:1.25-alpine"],
            check=True, capture_output=True,
        )
        subprocess.run(
            ["docker", "run", "-d", "--rm", "--network", DOCKER_NET, "--name", "iso_ngx_auth", "-p", "18097:80", "-v", f"{c2_conf}:/etc/nginx/nginx.conf:ro", "nginx:1.25-alpine"],
            check=True, capture_output=True,
        )
        await asyncio.sleep(1.5)

        plan = [(1, 100), (10, 150), (50, 150)]
        runs = []
        for run_idx in (1, 2):
            for c, n in plan:
                s1 = await bench_http("http://127.0.0.1:5000", "/login", n, c)
                s2 = await bench_http("http://127.0.0.1:18096", "/login", n, c)
                s3 = bench_pdp_internal(n, c)
                s4 = await bench_http("http://127.0.0.1:18097", "/login", n, c)
                s5 = await bench_http("http://127.0.0.1:8080", "/login", n, c)
                runs.append({
                    "run": run_idx,
                    "concurrency": c,
                    "n": n,
                    "1_direct_ssr": s1,
                    "2_nginx_to_ssr_no_pdp": s2,
                    "3_pdp_only_internal": s3,
                    "4_nginx_auth_request_pdp_only": s4,
                    "5_full_nginx_pdp_ssr": s5,
                })

        (OUT_DIR / "fair_perf_results.json").write_text(json.dumps(runs, indent=2), encoding="utf-8")
        compact = [
            {
                "run": r["run"],
                "c": r["concurrency"],
                "n": r["n"],
                **{k: {kk: vv for kk, vv in v.items() if kk != "raw_latencies_ms"}
                   for k, v in r.items() if isinstance(v, dict)},
            }
            for r in runs
        ]
        print(json.dumps(compact, indent=2))
    finally:
        subprocess.run(["docker", "rm", "-f", "iso_ngx_ssr"], capture_output=True)
        subprocess.run(["docker", "rm", "-f", "iso_ngx_auth"], capture_output=True)


if __name__ == "__main__":
    asyncio.run(main())
